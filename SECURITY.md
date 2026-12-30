# Política de segurança

## Versões suportadas

O projeto está em preview de desenvolvimento (`0.1.0-dev`) e ainda não tem release publicada. Correções de segurança entram na `main`; não há backport.

## Reportar uma vulnerabilidade

Não descreva a vulnerabilidade em issue, pull request ou discussão pública. Use o reporte privado de vulnerabilidade do GitHub: aba **Security** do repositório, botão **Report a vulnerability** ([link direto](https://github.com/gleitoncampos/claude-init-pro/security/advisories/new)).

Inclua no reporte:

- versão ou commit do Claude Init Pro, versão do Claude Code, sistema operacional e versão do Python;
- passos para reproduzir e o impacto observado;
- se o problema exige um alvo preparado, uma fixture mínima que o reproduza, sem segredo real.

## Escopo

Entram no escopo, por exemplo: escrita fora da raiz do alvo, execução de código do projeto inspecionado durante a detecção, exposição de conteúdo de arquivo sensível em diff, plano ou backup, apply sem aprovação válida e rede em script distribuído.

O guard PreToolUse e as regras de permissão geradas não são fronteira de segurança. Os bypasses conhecidos e os riscos residuais estão no [modelo de ameaças](docs/SECURITY.md); um bypass já listado lá não é vulnerabilidade nova, mas uma forma nova de contornar o guard pode ser reportada como issue comum.
