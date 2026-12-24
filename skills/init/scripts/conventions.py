"""Static project conventions identified by known paths."""

CI = {
    ".circleci/config.yml": "CircleCI",
    ".gitlab-ci.yml": ".gitlab-ci.yml",
    ".github/workflows": ".github/workflows",
    ".azure-pipelines.yml": "Azure Pipelines",
    "azure-pipelines.yml": "Azure Pipelines",
    "Jenkinsfile": "Jenkins",
}
DIRECTORIES = ("app", "docs", "lib", "packages", "src", "test", "tests")
FORMATTERS = {
    "prettier": (
        ".prettierrc", ".prettierrc.json", ".prettierrc.yml", ".prettierrc.yaml",
        ".prettierrc.json5", ".prettierrc.toml",
        ".prettierrc.js", ".prettierrc.cjs", ".prettierrc.mjs",
        ".prettierrc.ts", ".prettierrc.cts", ".prettierrc.mts",
        "prettier.config.js", "prettier.config.cjs", "prettier.config.mjs",
        "prettier.config.ts", "prettier.config.cts", "prettier.config.mts",
    ),
    "@biomejs/biome": ("biome.json", "biome.jsonc"),
}
LINTERS = {
    "eslint": ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs",
               "eslint.config.ts", "eslint.config.cts", "eslint.config.mts", ".eslintrc", ".eslintrc.js", ".eslintrc.json",
               ".eslintrc.cjs", ".eslintrc.yml", ".eslintrc.yaml"),
}


def collect_conventions(present, existing, facts, emit, conflicts):
    for path, service in CI.items():
        if present(path, directory=path == ".github/workflows"):
            emit("project_signal", service, path)
    for path in DIRECTORIES:
        if present(path, directory=True):
            emit("project_signal", path, path)
    for kind, groups in (("formatter_signal", FORMATTERS), ("project_signal", LINTERS)):
        for tool, paths in groups.items():
            for path in paths:
                if present(path):
                    emit(kind, tool, path)

    formatters = {fact["value"] for fact in facts
                  if fact["kind"] == "formatter_signal" and fact["value"] in FORMATTERS}
    if len(formatters) > 1:
        conflicts.append("Multiple declared formatters; choose scope and precedence manually.")
    if "AGENTS.md" in existing:
        conflicts.append("AGENTS.md exists; preserve project instruction precedence and choose a strategy manually.")
    if ".claude/commands" in existing:
        conflicts.append("Legacy .claude/commands found; review migration and preserve existing instructions.")
    if ".mcp.json" in existing:
        conflicts.append("Existing MCP configuration requires manual secret-safe review; contents not read.")
