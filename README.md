# Claude Init Pro

Plugin independente para inicializar projetos no Claude Code de forma determinística, revisável e idempotente: sem alterações no alvo, a segunda execução após o apply não propõe mudanças (verificado em sessão real com Node.js e por testes com Node.js e Python). **Escreve no alvo somente após aprovação explícita.** Não é um plugin oficial da Anthropic.

## Executar

Requisitos do motor: Python 3.11+ em Linux/macOS. Nenhuma dependência externa.

```sh
python3 skills/init/scripts/detect.py --root /caminho/do/projeto
python3 skills/init/scripts/detect.py --filesystem --root /caminho/do/projeto
python3 skills/init/scripts/plan.py --root /caminho/do/projeto --dry-run
python3 -m unittest discover -s tests -v
```

Integração Claude Code (validada em runtime no Claude Code 2.1.358, Linux; macOS não testado):

```sh
claude plugin validate --strict /caminho/claude-init-pro
cd /caminho/do/projeto
claude --plugin-dir /caminho/claude-init-pro
```

Na sessão, `/init-pro:init`. Testado no Claude Code 2.1.358 em Linux (Ubuntu 26.04, Python 3.14): `--plugin-dir`, plano dry-run, apply com e sem hooks, guard, format e permissões. Pelo marketplace local (`claude plugin marketplace add` e `claude plugin install`, escopo de projeto), sem `--plugin-dir`, a sessão carregou `/init-pro:init`, apresentou o plano dry-run sem alterar o alvo e, depois de aprovado, aplicou os hooks `guard` e `format`. Não testado no macOS.

## Instalação pelo marketplace

O repositório é também um marketplace (`claude-init-pro`) com o plugin `init-pro`:

```sh
claude plugin marketplace add gleitoncampos/claude-init-pro
claude plugin install init-pro@claude-init-pro
```

A instalação foi testada com o marketplace a partir de um clone local (`claude plugin marketplace add /caminho/claude-init-pro`, escopo de projeto). Direto do GitHub (`claude plugin marketplace add gleitoncampos/claude-init-pro` e `claude plugin install init-pro@claude-init-pro`, em configuração isolada), a instalação funcionou no Claude Code 2.1.358; a sessão de dry-run usou essa cópia instalada com `--plugin-dir`. Em 2026-12-30, uma sessão real no Linux instalou o plugin por um marketplace local de diretório e rodou dry-run, apply aprovado e segunda execução sem alterações numa fixture Node.js; a evidência da validação está registrada na [#15](https://github.com/gleitoncampos/claude-init-pro/issues/15).

## Compatibilidade

- Claude Code: testado no 2.1.358, que é a versão mínima, declarada em `engines.claude-code` no `plugin.json`.
- Sistema: Linux testado em sessão real do Claude Code (Ubuntu 26.04.1). macOS só com testes automáticos no CI (suíte e `claude plugin validate --strict`), sem sessão real do Claude Code. Windows não é suportado.
- Python: 3.11+; o CI cobre 3.11, 3.12 e 3.13.

## Limites da 0.1.0

- Inspeção estática de sinais conhecidos na raiz, com limite de leitura por manifesto; não executa comandos do alvo. O planner usa detecção na raiz e verifica regras de ignore para os destinos propostos.
- O relatório opcional `detect.py --filesystem` usa Git para inventário recursivo limitado. Veja [contrato e limites](docs/CONTRACT.md#relatório-de-metadados-do-filesystem-e-git).
- Sugere apenas comandos Node.js declarados por nome; não imprime corpo de scripts, não cria allowlists e não abre MCP ou arquivos de segredo. Os comandos detectados não são automaticamente confiáveis.
- Gera diffs de criação de CLAUDE.md e de uma rule de testes com evidência. Para arquivos existentes, mostra apenas a nova seção gerenciada ou as regras propostas, sem expor o conteúdo anterior. Hash determinístico informativo, não mecanismo de aprovação.
- Settings conservadores aparecem como proposta em Node.js, com allow vazio. As regras de permissão não substituem sandbox. A CLI Python tem [apply para criação e modificação](docs/CONTRACT.md#apply-experimental-para-novos-arquivos), com backup privado e recuperação. O comando do Claude Code expõe esse fluxo e só aplica depois da aprovação do `approval_id`. Os hooks `guard` e `format` são opt-in e foram validados em sessão no Claude Code 2.1.358 (Linux); macOS não testado. Não há garantia de segurança contra mudanças concorrentes no filesystem; use em repositório local confiável, sem editores externos ativos durante o apply e a recuperação.
- Sem telemetria, sem rede, sem auto-commit no alvo. Distribuído sob a licença MIT ([LICENSE](LICENSE)).

## Documentação

- [Especificação original](docs/SPECIFICATION.md)
- [Roadmap e critérios de aceite](docs/ROADMAP.md)
- [Contrato de inventário e plano](docs/CONTRACT.md)
- [Modelo de ameaças](docs/SECURITY.md)
- [Decisões iniciais](docs/DECISIONS.md)
- [Como contribuir](CONTRIBUTING.md)
- [Política de segurança e reporte de vulnerabilidade](SECURITY.md)
- [Changelog](CHANGELOG.md)
