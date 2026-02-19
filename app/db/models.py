import datetime

from sqlalchemy import Column, Integer, String, Boolean, DateTime, ForeignKey

from app.db import Base


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=True)
    login = Column(String, nullable=True)

    add_date = Column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.UTC),
        nullable=False,
    )

    last_note_date = Column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.UTC),
        nullable=True,
    )

    is_blocked = Column(Boolean, default=False)
    is_admin = Column(Boolean, default=False)


class Note(Base):
    __tablename__ = "notes"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey('users.id', ondelete="CASCADE"), nullable=False)
    chat_id = Column(Integer, nullable=False, server_default='-1')

    create_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.UTC),
        nullable=False,
    )
    edit_at = Column(DateTime, nullable=True)
    closed_at = Column(DateTime, nullable=True)


class NoteText(Base):
    __tablename__ = "note_texts"
    id = Column(Integer, primary_key=True)
    note_id = Column(Integer, ForeignKey('notes.id', ondelete="CASCADE"), nullable=False)
    index = Column(Integer, autoincrement="auto", default=1)

    create_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.datetime.now(datetime.UTC),
        nullable=False,
    )
    edit_at = Column(DateTime, nullable=True)
    text = Column(String, nullable=False)
