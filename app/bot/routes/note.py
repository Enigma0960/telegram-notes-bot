import logging

from aiogram import Router, F
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, FSInputFile
from aiogram.filters import StateFilter, Command
from aiogram.fsm.state import State, StatesGroup
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.services.note import (
    create_note,
    close_note,
    add_note_text,
    get_note,
    get_note_texts,
    print_day_notes,
    make_day_notes,
    get_last_note,
)
from app.bot.services.user import get_user

logger = logging.getLogger(__name__)

note_router = Router()


class NoteState(StatesGroup):
    EditNote = State()


@note_router.message(StateFilter(None), Command("note"))
async def _create_note(message: Message, session: AsyncSession, state: FSMContext):
    logger.info(f"[_create_note] User {message.from_user.id} created note")

    try:
        user = await get_user(session=session, user_id=message.from_user.id)

        note = await get_last_note(session=session, user_id=message.from_user.id, chat_id=message.chat.id)
        if note is not None:
            is_new = False
        else:
            is_new = True
            note = await create_note(session=session, user_id=message.from_user.id, chat_id=message.chat.id)
    except RuntimeError as e:
        return await message.answer("User is blocked")
    except ValueError as e:
        return await message.answer("User not found, send `/start` command")

    await state.set_state(NoteState.EditNote)
    await state.update_data(note_id=note.id)

    if is_new:
        if user.is_admin:
            return await message.answer(f"Note created. ID: {note.id}")
        return await message.answer(f"Note created.\nSend your text to add it to the note.")
    else:
        if user.is_admin:
            return await message.answer(f"Note opened. ID: {note.id}")
        return await message.answer(f"Note created.\nSend your text to add it to the note.")


@note_router.message(StateFilter(NoteState.EditNote), Command("close"))
async def _close_note(message: Message, session: AsyncSession, state: FSMContext):
    logger.info(f"[_close_note] User {message.from_user.id} closed note")

    data = await state.get_data()
    await state.clear()

    if data.get("note_id") is None:
        return await message.answer("Note not found")

    try:
        user = await get_user(session=session, user_id=message.from_user.id)
        note = await close_note(session=session, user_id=message.from_user.id, note_id=data["note_id"])
    except RuntimeError as e:
        return await message.answer("User is blocked")
    except ValueError as e:
        return await message.answer("User not found, send `/start` command")

    if user.is_admin:
        return await message.answer(f"Note closed. ID: {note.id}")
    return await message.answer("Note closed.")


@note_router.message(StateFilter(NoteState.EditNote), Command("note"))
async def _close_and_create_note(message: Message, session: AsyncSession, state: FSMContext):
    logger.info(f"[_close_and_create_note] User {message.from_user.id} closed and created note")

    await _close_note(message, session, state)
    await state.clear()
    return await _create_note(message, session, state)


@note_router.message(StateFilter(NoteState.EditNote), Command("show"))
async def _print_edit_note(message: Message, session: AsyncSession, state: FSMContext):
    logger.info(f"[_print_edit_note] User {message.from_user.id} printed edit note")

    data = await state.get_data()
    if data.get("note_id") is None:
        return await message.answer("Note not found")

    texts = await get_note_texts(session=session, user_id=message.from_user.id, note_id=data["note_id"])

    response = ""
    for text in texts:
        response += f"{text.index}. {text.text}\n"

    return await message.answer(response)


@note_router.message(StateFilter(None), Command("show"))
async def _print_note(message: Message, session: AsyncSession, state: FSMContext):
    logger.info(f"[_print_note] User {message.from_user.id} printed note")
    return await message.answer("Note not found")


@note_router.message(Command("preview"))
async def _preview_note(message: Message, session: AsyncSession):
    text = await print_day_notes(session=session, user_id=message.from_user.id)
    return await message.answer(
        f"Notes for today:\n"
        f"{text}"
    )


@note_router.message(Command("make"))
async def _make_note(message: Message, session: AsyncSession):
    out = await make_day_notes(session=session, user_id=message.from_user.id, chat_id=message.chat.id)
    document = FSInputFile(path=out, filename=out.name)
    return await message.bot.send_document(message.chat.id, document=document, caption=f"Notes for today")


@note_router.message(Command(""))
def unknown_command(message: Message):
    return message.answer("Unknown command")


@note_router.message(StateFilter(NoteState.EditNote), F.text)
async def _add_note_text(message: Message, session: AsyncSession, state: FSMContext):
    logger.info(f"[_add_note_text] User {message.from_user.id} added text to the note")

    data = await state.get_data()

    if data.get("note_id") is None:
        return await message.answer("Note not found")

    try:
        user = await get_user(session=session, user_id=message.from_user.id)
        note = await get_note(session=session, user_id=message.from_user.id, note_id=data["note_id"])

        note_text = await add_note_text(
            session=session,
            user_id=message.from_user.id,
            note_id=note.id,
            text=message.text
        )

    except RuntimeError as e:
        return await message.answer("User is blocked")
    except ValueError as e:
        return await message.answer("User not found, send `/start` command")

    if note_text is None:
        return await message.answer("Note text not added")

    if user.is_admin:
        return await message.answer(f"Text added to the note. ID: {note_text.id}")

    return await message.answer("Text added to the note.")


@note_router.message(StateFilter(None), F.text)
async def _creat_note_and_add_text(message: Message, session: AsyncSession, state: FSMContext):
    await _create_note(message, session, state)
    return await _add_note_text(message, session, state)


@note_router.message()
async def _default_message(message: Message):
    return message.answer("Unknown message")
