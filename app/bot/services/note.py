import datetime

from pathlib import Path
from typing import Optional, List
from aiogram import Bot
from aiogram.types import FSInputFile
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from jinja2 import Environment, FileSystemLoader, select_autoescape

from app.db import User, Note, NoteText
from app.bot.services.user import get_user
from app.db.base import get_database
from app.settings import get_settings


async def _user_update_note(session: AsyncSession, user_id: int):
    user: Optional[User] = await session.get(User, user_id)
    if user is None:
        raise ValueError("User not found")
    if user.is_blocked:
        raise RuntimeError("User is blocked")

    user.last_note_date = datetime.datetime.now()


async def create_note(session: AsyncSession, user_id: int, chat_id: int) -> Note:
    user: Optional[User] = await get_user(session=session, user_id=user_id)
    if user is None:
        raise ValueError("User not found")
    if user.is_blocked:
        raise RuntimeError("User is blocked")

    note = Note(user_id=user.id, chat_id=chat_id)
    session.add(note)
    await _user_update_note(session=session, user_id=user_id)
    await session.flush()
    return note


async def get_last_note(session: AsyncSession, user_id: int, chat_id: int) -> Optional[Note]:
    stmt = select(Note).where(and_(
        Note.user_id == user_id,
        Note.chat_id == chat_id,
        func.date(Note.closed_at) == datetime.date.today(),
        Note.closed_at.is_(None),
    ))
    return (await session.execute(stmt)).scalars().first()


async def get_note(session: AsyncSession, user_id: int, note_id: int) -> Optional[Note]:
    user: Optional[User] = await get_user(session=session, user_id=user_id)
    if user is None:
        raise ValueError("User not found")
    if user.is_blocked:
        raise RuntimeError("User is blocked")

    note: Optional[Note] = await session.get(Note, note_id)
    if note is None:
        return None

    if note.user_id != user_id:
        raise ValueError("Note not found")

    return note


async def add_note_text(session: AsyncSession, user_id: int, note_id: int, text: str) -> Optional[NoteText]:
    note: Optional[Note] = await get_note(session=session, user_id=user_id, note_id=note_id)
    if note is None:
        raise ValueError("Note not found")
    if note.closed_at is not None:
        raise RuntimeError("Note is closed")

    texts = await get_note_texts(session=session, user_id=user_id, note_id=note_id)
    if len(texts) > 0:
        last_text = texts[-1]
        index = last_text.index + 1
    else:
        index = 1

    note_text = NoteText(note_id=note.id, text=text, index=index)
    session.add(note_text)
    await _user_update_note(session=session, user_id=user_id)
    await session.flush()
    return note_text


async def get_note_text(session: AsyncSession, user_id: int, note_id: int, text_id: int) -> Optional[NoteText]:
    note: Optional[Note] = await get_note(session=session, user_id=user_id, note_id=note_id)
    if note is None:
        raise ValueError("Note not found")
    note_text: Optional[NoteText] = await session.get(NoteText, text_id)
    return note_text


async def get_note_texts(session: AsyncSession, user_id: int, note_id: int) -> List[NoteText]:
    note: Optional[Note] = await get_note(session=session, user_id=user_id, note_id=note_id)
    if note is None:
        raise ValueError("Note not found")

    stmt = select(NoteText).where(NoteText.note_id == note.id)
    texts = (await session.execute(stmt)).scalars() or []
    texts = sorted(texts, key=lambda x: x.index)
    return list(texts)


async def remove_note_text(session: AsyncSession, user_id: int, note_id: int, text_id: int) -> Note:
    note = await get_note(session=session, user_id=user_id, note_id=note_id)
    if note is None:
        raise ValueError("Note not found")
    if note.closed_at is not None:
        raise RuntimeError("Note is closed")
    note_text = await get_note_text(session=session, user_id=user_id, note_id=note_id, text_id=text_id)
    if note_text is None:
        raise ValueError("Note text not found")
    await session.delete(note_text)
    await _user_update_note(session=session, user_id=user_id)
    await session.flush()
    return note


async def close_note(session: AsyncSession, user_id: int, note_id: int) -> Note:
    user: Optional[User] = await get_user(session=session, user_id=user_id)
    if user is None:
        raise ValueError("User not found")
    if user.is_blocked:
        raise RuntimeError("User is blocked")

    note = await get_note(session=session, user_id=user_id, note_id=note_id)
    if note is None:
        raise ValueError("Note not found")
    note.closed_at = datetime.datetime.now()
    await _user_update_note(session=session, user_id=user_id)
    await session.flush()
    return note


async def print_day_notes(session: AsyncSession, user_id: int):
    day_data = datetime.date.today()

    notes: List[Note] = (
                            (await session.
                             execute(
                                select(Note).where(func.date(Note.closed_at) == day_data))
                             ).scalars().all()
                        ) or []

    result = ""
    for note in notes:
        note_text = f"[{note.closed_at.strftime('%d.%m.%Y %H:%M')}]:\n"
        texts = await get_note_texts(session=session, user_id=user_id, note_id=note.id)
        for text in texts:
            note_text += f"{text.text}\n"
        result += note_text + "\n"
    return result


async def notes_by_day(session: AsyncSession, user_id: int, day: datetime.date, chat_id: Optional[int] = None
                       , is_closed: bool = False) -> List[Note]:
    stmt = select(Note).where(and_(
        func.data(Note.create_at) == day,
        func.date(Note.closed_at) == day if is_closed else True,
        Note.user_id == user_id,
        Note.chat_id == chat_id if chat_id is not None else True,
    ))
    return (await session.execute(stmt)).scalars().all() or []


async def make_day_notes(session: AsyncSession, user_id: int, chat_id: int) -> Path:
    settings = get_settings()

    template_path = Path(settings.template).parent
    template_file = Path(settings.template).name

    env = Environment(
        loader=FileSystemLoader(template_path),
        autoescape=select_autoescape(enabled_extensions=())
    )
    template = env.get_template(template_file)

    day_data = datetime.date.today()
    notes_data: List[Note] = await notes_by_day(session=session, user_id=user_id, chat_id=chat_id, day=day_data)

    notes = []
    for note in notes_data:
        texts = await get_note_texts(session=session, user_id=user_id, note_id=note.id)
        note_text = "\n".join([f"{text.text}" for text in texts])
        note_data = {"time": note.closed_at.strftime("%H:%M"), "text": note_text}
        notes.append(note_data)

    data = {
        "date": day_data.strftime("%d.%m.%Y"),
        "notes": notes,
    }

    md = template.render(**data)

    out_path = Path(settings.output, str(user_id))
    out_path.mkdir(parents=True, exist_ok=True)
    out_file = Path(out_path, f"{day_data}.md")
    with open(out_file, "w") as f:
        f.write(md)
    return out_file


async def send_day_notes(bot: Bot):
    print("Send day notes")

    if bot is None:
        raise ValueError("Bot not found")

    database = get_database()
    day_data = datetime.date.today()

    async with database.session() as session:
        stmt = select(User).where(func.date(User.last_note_date) == day_data)
        users: List[User] = (await session.execute(stmt)).scalars().all() or []

        for user in users:
            if user.is_blocked:
                continue
            notes: List[Note] = await notes_by_day(session=session, user_id=user.id, day=day_data, is_closed=False)

            for note in notes:
                if note.closed_at is not None:
                    continue
                await close_note(session=session, user_id=user.id, note_id=note.id)

            chats = set((note.chat_id for note in notes))
            for chat_id in chats:
                out: Path = await make_day_notes(session=session, user_id=user.id, chat_id=chat_id)
                document = FSInputFile(path=str(out), filename=out.name)
                await bot.send_document(chat_id, document=document, caption=f"Notes for today")
