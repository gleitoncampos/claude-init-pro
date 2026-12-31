# Changelog

## 0.1.0

Compatibilidade: Claude Code 2.1.358, versão mínima declarada em `engines.claude-code`. Sessão real do Claude Code só no Linux (Ubuntu 26.04.1), com fixture Node.js: instalação por marketplace local de diretório, `/init-pro:init` com dry-run, apply aprovado e segunda execução sem alterações, hooks `guard` e `format` aplicados pelo marketplace local com Claude Haiku, que replanejou com `--hooks` (format reformatou `.js` com o prettier local; guard bloqueou `rm -rf .` dentro de `bash -c` e escrita em `.git/description`), e checklist `/context`, `/permissions`, `/hooks` e `/mcp`. macOS só com testes automáticos no CI (suíte e `claude plugin validate --strict`), sem sessão real. Windows não é suportado.

- Plugin `init-pro` e marketplace `claude-init-pro`, instaláveis pelo GitHub (`claude plugin marketplace add` e `claude plugin install`, testado no Linux com Claude Code 2.1.358 em configuração isolada).
- Detector estático e planner read-only de escopo limitado.
- Contrato v1 validado para inventário e plano somente leitura, com hash canônico portável.
- Evidências Node.js para gerenciadores de pacotes e formatadores declarados.
- Detecção Python: gerenciadores (uv, Poetry, pip, Pipenv) e comandos de pytest e ruff declarados, inclusive em `pytest.toml`, `.pytest.toml`, `.pytest.ini`, `[tool.pytest]` e `.ruff.toml`, na precedência de cada ferramenta.
- Sinais estáticos de CI, diretórios, formatadores, linters e instruções legadas.
- Propostas de merge limitado para a seção gerenciada de CLAUDE.md, permissões e regras locais de ignore.
- Fixtures, testes unitários e workflow de CI.
- Especificação original, roadmap e modelo de ameaças.
- Apply pela CLI Python para novos arquivos e modificações aprovadas, com backup privado, aprovação e recuperação. Operações do init-pro com o mesmo estado são bloqueadas; editores externos não participam do bloqueio: nada deles é sobrescrito ou apagado, mas a disputa pode terminar em conflito.
- Validação pós-apply dos arquivos escritos, com rollback em falha, e relatório com `validated`, `checklist` e `warnings`.
- Comando `/init-pro:init` expõe preflight, apply após aprovação explícita e recover.
- O `approval_id` passa a ser `<nonce>.<digest>`, novo a cada preflight e consumido pelo apply: reaplicar exige nova aprovação.
- Hook PostToolUse de formatação opt-in (`--hooks format`): roda o único formatter local declarado (prettier, biome ou ruff) no arquivo editado, sem shell, com timeout de 20 s e sem desfazer a edição em caso de falha.
- Plano sem hooks pedidos aponta `--hooks guard`, `--hooks format` ou `--hooks guard,format` em `.claude/hooks/`, e `.mcp.json` informa que não é gerado na 0.1.0.
- `/init-pro:init` instrui o modelo a esperar a resposta sobre hooks e a só rodar o preflight num plano cujo `hooks_requested` corresponde à escolha. Em três sessões reais com Claude Haiku, sem apply e sem pedir o replan, as três replanejaram com `--hooks` antes do preflight; como rodaram já com a regra nova, não provam que ela era necessária. Em duas delas o modelo foi ao preflight sem mostrar o novo plano, e na terceira mostrou só um resumo.
- Depois do replan com hooks, `/init-pro:init` manda escrever o novo plano no texto da resposta e perguntar antes do preflight, sem rodá-lo no mesmo turno. Em três sessões reais com Claude Haiku, sem pedir o plano, as três escreveram o novo plano no texto (ações, `guard.py` e `format.py` com eventos e matchers) e só rodaram o preflight depois do "sim"; as três resumiram os hooks em prosa, sem o diff deles.
- Licença MIT.
- Inventário recursivo `detect.py --filesystem`: não segue symlinks, só registra a presença de sensíveis, respeita regras de ignore e lê o índice Git isolado, recusando entradas com `..`.
- Templates de `CLAUDE.md` (até 200 linhas, sem timestamp) e da rule de testes com `paths`, gerados só com evidência.
- Proposta de `.claude/settings.json` novo com `allow` vazio e regras fixas de `ask` e `deny`; settings existente com `bypassPermissions`, `allow` Bash cujo curinga vale por um comando inteiro (só atribuições antes do `*`, shell, wrapper, `find`, interpretador com só opções antes do `*` ou subcomando que executa outro comando, como `npm exec` e `uv run`, salvo com operando fixo depois dele, ou programa desses com o subcomando no curinga, como `npm:*`) ou `allow` cujo padrão cobre o `ask`/`deny` proposto, inclusive com opção global do Git antes do subcomando, vira revisão manual.
- Destino rastreado com alteração local não commitada (tamanho ou mtime diferente do índice, ou removido) vira revisão manual no plano, sem abrir o arquivo; testes do limite de 200 linhas no render e no merge de `CLAUDE.md`.
- Suíte de regressão: primeira aplicação Node.js confere os artefatos pelo hash do plano, o plano refeito depois do apply só aceita `skip` ou `deferred`, hook de formatação recusado não é registrado e a suíte bloqueia rede no processo; nos scripts distribuídos, só recusa `import` estático de uma lista fechada de módulos de rede e SDKs de modelo (import dinâmico ou módulo fora da lista passa).
- O aviso de Git em `limitations` e `warnings` passa a dizer o que o plano confere (destinos rastreados contra o índice) e o que não detecta, em vez de dizer que o estado da árvore não é conferido.
- `CONTRIBUTING.md` e `SECURITY.md` com regras de contribuição, reporte de vulnerabilidade pelo reporte privado do GitHub e escopo; README com instalação pelo marketplace e compatibilidade.
- Versão mínima do Claude Code 2.1.358 declarada em `engines.claude-code` no `plugin.json`, e workflow de CI com `claude plugin validate --strict .`, que valida o marketplace e o plugin, em Linux e macOS, sem credenciais.
