from typing import List, Optional, Literal
from pydantic import BaseModel


class CommandInfo(BaseModel):
    cmd: str
    description: str
    example: Optional[str] = None
    type: Literal['base', 'user', 'admin'] = "base"


_COMMANDS = [
    # Base
    CommandInfo(cmd="/start", description="Start bot"),
    CommandInfo(cmd="/help", description="Show help"),

    # User
    CommandInfo(cmd="/note", description="Create note", example="`/note text`", type="user"),
    CommandInfo(cmd="/show", description="Show current or all notes", example="`/show`", type="user"),
    CommandInfo(cmd="/close", description="Close notes", example="`/close`", type="user"),
    CommandInfo(cmd="/preview", description="Preview note", example="`/preview`", type="user"),
    CommandInfo(cmd="/make", description="Make notes and sand .md file", example="`/make`", type="user"),

    # Admin
    # CommandInfo(cmd="/set-role", description="Set user role", example="`/set_role user_id role`", type="admin"),
    # CommandInfo(cmd="/ban", description="Ban user", example="`/ban user_id`", type="admin"),
    # CommandInfo(cmd="/unban", description="Unban user", example="`/unban user_id`", type="admin"),
    # CommandInfo(cmd="/ban-list", description="Show banned user", example="`ban-list`", type="admin"),
]


def get_commands(type: Literal['base', 'user', 'admin'] = "base") -> List[CommandInfo]:
    commands = [item for item in _COMMANDS if item.type == type]
    return commands


def get_setup_commands() -> str:
    commands = get_commands(type="base")
    command_format = "{cmd} - {description}"

    lines = map(lambda cmd: command_format.format(**cmd.__dict__), commands)
    return "\n".join(lines)


def get_base_commands() -> str:
    command_format = "\t{cmd} - {description}"
    base_commands = get_commands(type="base")
    user_commands = get_commands(type="user")

    lines = ["Base commands:"]
    lines += map(lambda cmd: command_format.format(**cmd.__dict__), base_commands)
    lines.append("User commands:")
    lines += map(lambda cmd: command_format.format(**cmd.__dict__), user_commands)

    return "\n".join(lines)


def get_admin_commands() -> str:
    command_format = "\t{cmd} - {description}"
    base_commands = get_commands(type="base")
    user_commands = get_commands(type="user")
    admin_commands = get_commands(type="admin")

    lines = ["Base commands:"]
    lines += map(lambda cmd: command_format.format(**cmd.__dict__), base_commands)
    lines.append("User commands:")
    lines += map(lambda cmd: command_format.format(**cmd.__dict__), user_commands)
    lines.append("Admin commands:")
    lines += map(lambda cmd: command_format.format(**cmd.__dict__), admin_commands)

    return "\n".join(lines)
