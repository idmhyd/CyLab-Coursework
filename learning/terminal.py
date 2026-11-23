"""A small virtual filesystem interpreter. Never calls a shell or real filesystem."""

import posixpath
import shlex

MAX_COMMAND = 200
MAX_OUTPUT = 4000
MAX_FILES = 30
MAX_HISTORY = 30
MAX_REQUESTS = 30
USAGE = "Supported: pwd | ls [path] | cd [path] | cat path | grep 'text' path"


def virtual_files(virtual_file_contents):
    """Validate the supplied files and derive their parent directories."""
    if (
        not isinstance(virtual_file_contents, dict)
        or not 1 <= len(virtual_file_contents) <= MAX_FILES
    ):
        raise ValueError("Invalid virtual filesystem.")
    for file_path, content in virtual_file_contents.items():
        if (
            not isinstance(file_path, str)
            or not file_path.startswith("/")
            or file_path.startswith("//")
            or posixpath.normpath(file_path) != file_path
            or len(file_path) > 250
            or not isinstance(content, str)
            or len(content) > MAX_OUTPUT
        ):
            raise ValueError("Invalid virtual file.")
    virtual_directories = {"/"}
    for file_path in virtual_file_contents:
        parent_directory = posixpath.dirname(file_path)
        while parent_directory != "/":
            virtual_directories.add(parent_directory)
            parent_directory = posixpath.dirname(parent_directory)
    if virtual_directories.intersection(virtual_file_contents):
        raise ValueError("A virtual file cannot also be a directory.")
    return virtual_file_contents, virtual_directories


def resolve(current_directory, requested_path):
    # POSIX string manipulation only; / is the virtual root, never a host path.
    joined_path = posixpath.join(current_directory, requested_path)
    return posixpath.normpath("/" + joined_path.lstrip("/"))


def execute(virtual_file_contents, current_directory, command):
    """Return the next virtual directory and the command's text output."""
    files_by_path, virtual_directories = virtual_files(virtual_file_contents)
    if current_directory not in virtual_directories:
        current_directory = "/"
    if not isinstance(command, str) or not command.strip() or len(command) > MAX_COMMAND:
        return current_directory, "Enter a command of 1–200 characters."
    if any(character in command for character in ";|&><`$\x00\n\r"):
        return current_directory, "Shell operators and substitutions are not supported."
    try:
        command_parts = shlex.split(command)
    except ValueError:
        return (
            current_directory,
            "Unmatched quote. Use a single command with quoted arguments if needed.",
        )
    command_name, *command_arguments = command_parts
    argument_count = len(command_arguments)
    if any(argument.startswith("-") for argument in command_arguments):
        return current_directory, USAGE

    if command_name == "pwd" and argument_count == 0:
        return current_directory, current_directory
    if command_name == "ls" and argument_count <= 1:
        requested_path = current_directory
        if command_arguments:
            requested_path = resolve(current_directory, command_arguments[0])
        if requested_path in files_by_path:
            return current_directory, posixpath.basename(requested_path)
        if requested_path not in virtual_directories:
            return current_directory, "No such virtual directory."
        entries = []
        all_virtual_paths = set(files_by_path) | virtual_directories
        for entry_path in sorted(all_virtual_paths):
            if entry_path == "/" or posixpath.dirname(entry_path) != requested_path:
                continue
            entry_name = posixpath.basename(entry_path)
            if entry_path in virtual_directories:
                entry_name += "/"
            entries.append(entry_name)
        return current_directory, "\n".join(entries) or "(empty directory)"
    if command_name == "cd" and argument_count <= 1:
        requested_path = "/"
        if command_arguments:
            requested_path = resolve(current_directory, command_arguments[0])
        if requested_path not in virtual_directories:
            return current_directory, "No such virtual directory."
        return requested_path, f"Directory: {requested_path}"
    if command_name == "cat" and argument_count == 1:
        file_path = resolve(current_directory, command_arguments[0])
        return current_directory, files_by_path.get(file_path, "No such virtual file.")
    if command_name == "grep" and argument_count == 2:
        search_text, requested_path = command_arguments
        if not 1 <= len(search_text) <= 100:
            return current_directory, USAGE
        file_path = resolve(current_directory, requested_path)
        if file_path not in files_by_path:
            return current_directory, "No such virtual file."
        # Literal substring matching, never regular expressions or shell expansion.
        matching_lines = [
            line for line in files_by_path[file_path].splitlines() if search_text in line
        ]
        return current_directory, "\n".join(matching_lines) or "(no matching lines)"
    return current_directory, USAGE
