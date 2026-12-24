"""Extract declared Python signals without importing or running target code."""

LOCK_MANAGERS = {"uv", "poetry", "pipenv"}
PREFIXES = {"uv": "uv run ", "poetry": "poetry run "}


def python_signals(pyproject, present, lock_managers, fact, conflicts, limitations):
    tool = (pyproject or {}).get("tool")
    tool = tool if isinstance(tool, dict) else {}
    managers = LOCK_MANAGERS.intersection(lock_managers)
    for name in PREFIXES:
        if name in tool:
            managers.add(name)
            fact("package_manager_signal", name, f"pyproject.toml:tool.{name}")
    if present("requirements.txt"):
        managers.add("pip")
        fact("package_manager_signal", "pip", "requirements.txt")

    # A dedicated file takes precedence over the pyproject.toml table, as in pytest and ruff.
    pytest_table = tool.get("pytest")
    pytest = None
    if present("pytest.ini"):
        pytest = "pytest.ini"
    elif isinstance(pytest_table, dict) and "ini_options" in pytest_table:
        pytest = "pyproject.toml:tool.pytest.ini_options"
    ruff = None
    if present("ruff.toml"):
        ruff = "ruff.toml"
    elif "ruff" in tool:
        ruff = "pyproject.toml:tool.ruff"
    if ruff:
        fact("formatter_signal", "ruff", ruff)

    if "pipenv" in managers:
        limitations.append("pipenv commands are not proposed")
    if len(managers) > 1:
        conflicts.append("Conflicting Python package managers; choose manually.")
        return []
    # An unreadable manifest may declare a manager, so no prefix can be trusted.
    if "pipenv" in managers or (pyproject is None and present("pyproject.toml")):
        return []

    prefix = PREFIXES.get(next(iter(managers), None), "")
    found = [("pytest", pytest), ("ruff check .", ruff), ("ruff format .", ruff)]
    return [
        {"command": prefix + command, "evidence": evidence, "execution_review_required": True}
        for command, evidence in found
        if evidence
    ]
