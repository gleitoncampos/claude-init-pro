# Contribuir

O Claude Init Pro está em preview de desenvolvimento (`0.1.0-dev`). Issues e pull requests são bem-vindos; mudanças fora do [roadmap](docs/ROADMAP.md) precisam de decisão do mantenedor antes da implementação.

## Antes de abrir

- Bug ou proposta: abra uma issue descrevendo o problema, a versão do Claude Code, o sistema operacional e a versão do Python.
- Vulnerabilidade: não abra issue pública com detalhes; siga a [política de segurança](SECURITY.md).

## Ambiente

Python 3.11+ em Linux ou macOS, sem dependência externa. Rodar a suíte:

```sh
python3 -m unittest discover -s tests -v
```

O CI roda a mesma suíte em Ubuntu e macOS, com Python 3.11, 3.12 e 3.13 ([workflow](.github/workflows/tests.yml)).

## Regras do projeto

- Biblioteca padrão do Python em runtime; nada de rede, telemetria ou SDK de modelo nos scripts distribuídos. A suíte bloqueia rede no processo.
- O alvo é dado não confiável: o detector não executa código, não importa módulos e não roda comandos do projeto inspecionado ([modelo de ameaças](docs/SECURITY.md)).
- Escrita no alvo só pelo apply, depois da aprovação do plano. Nada de auto-commit no alvo.
- Mudança no contrato de inventário ou de plano atualiza o [contrato](docs/CONTRACT.md) e os testes no mesmo PR.
- Documentação e mensagens de commit em português; código e identificadores em inglês.
- Comportamento novo vem com teste. Mudança visível ao usuário entra no [CHANGELOG](CHANGELOG.md).
- Não declarar como validado o que não foi testado: diga em que versão do Claude Code e em que sistema o comportamento foi conferido.

## Pull requests

- Uma branch por mudança, a partir da `main` atualizada.
- Commits no formato `tipo: descrição` (`feat`, `fix`, `test`, `docs`, `chore`), com `Refs #<issue>` no corpo.
- O PR vincula a issue, descreve o que mudou e traz a evidência reproduzível (comando e saída relevante).
- A suíte passa no CI antes do merge.
