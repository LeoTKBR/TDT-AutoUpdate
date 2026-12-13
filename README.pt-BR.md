# TDT ArcaneMP Server Updater

[English](README.md) | **Português (Brasil)**

Atualizador independente para servidores dedicados [ArcaneMP](https://arcane.mp/), desenvolvido para a comunidade Travessa do Tranco. Instala ou atualiza o runtime oficial pela API da MafiaHub antes de iniciar o servidor, no Windows e no Linux.

> **Não é um atualizador de clientes.** O launcher oficial já atualiza o cliente dos jogadores. Este projeto não é afiliado à MafiaHub nem ao ArcaneMP.

## Recursos

- Instalação automática do runtime em uma pasta nova e atualização de servidores existentes.
- Preparação automática do Python; sem `pip`, Node.js externo ou bibliotecas Python adicionais.
- Consulta à versão mais recente da MafiaHub a cada inicialização.
- Download seletivo de `server/` (Windows) ou `server-linux/` (Linux) por HTTP Range, quando disponível; fallback opcional para o ZIP completo, sem instalar o cliente.
- Suporte ao ZIP com pastas na raiz ou dentro de uma pasta versionada.
- Extração temporária, validação CRC do ZIP e lista de arquivos permitidos.
- Backup do runtime, restauração em caso de erro de instalação e recuperação de transação interrompida.
- Bloqueio de inicializações concorrentes feitas por este atualizador na mesma pasta.
- Preservação de configurações, resources customizados e dados.

## Requisitos

| Windows | Linux |
| --- | --- |
| Windows 10/11 ou Windows Server moderno, x64 (AMD64) | Linux x86-64 compatível com o runtime oficial; Ubuntu 24.04+ ou Debian 13+ recomendados |
| Windows PowerShell 5.1 ou superior | Bash e gerenciador de pacotes suportado |
| Permissão de escrita na pasta do servidor | Permissão de escrita e acesso a `sudo`/root para instalar dependências ausentes |
| Internet HTTPS para MafiaHub e python.org | Internet HTTPS para MafiaHub e repositórios do sistema |

Reserve espaço para o runtime, arquivos temporários, backups e, se necessário, o pacote completo. Recomenda-se pelo menos 2 GB livres para o atualizador, além do espaço necessário aos resources e ao banco de dados. O Windows usa Python portátil 3.14.11 x64, baixado de python.org e validado por SHA-256, sem instalação global e sem alterar o PATH. O Linux usa Python 3.9+ do sistema, instalando Python e certificados se necessário. Em Ubuntu 24.04+/Debian 13+, também prepara as bibliotecas oficiais do runtime via APT. Outros gerenciadores (DNF, YUM, Pacman e Zypper) são aceitos para Python e certificados, mas podem exigir bibliotecas adicionais para o servidor. O `sudo` pode solicitar a senha do administrador.

## Instalação

1. Baixe o ZIP deste repositório (GitHub: **Code → Download ZIP**) ou uma release publicada pelo mantenedor.
2. Extraia o pacote. Copie `start.bat`, `start.sh` e a pasta `updater/` para a raiz do servidor, onde fica `ArcaneMPServer.exe` ou `ArcaneMPServer`. Para uma instalação nova, use uma pasta vazia. Não copie o README por cima do README do seu projeto existente.
3. Pare qualquer instância do servidor que esteja em execução. Faça backup dos dados e do banco antes de atualizar um servidor em produção.
4. Execute o inicializador do seu sistema. O próprio script prepara as dependências, consulta a API, instala o runtime se necessário e inicia o servidor.

Não é necessário baixar o ZIP oficial do ArcaneMP, instalar Python manualmente ou extrair binários por fora. A instalação inicial cria `resources/`, `data/`, `logs/` e um `server.json` mínimo (porta 27015) se ainda não existirem. **Não instala Foundations, MySQL/MariaDB, mods ou configurações personalizadas.** Para um servidor completo com Foundations, siga a documentação correspondente e inicie o banco antes do servidor.

## Uso

### Windows

Dê dois cliques em `start.bat` ou execute no CMD:

```bat
start.bat
```

### Linux

Execute com Bash (não precisa alterar a permissão do script previamente):

```bash
bash start.sh
```

Se preferir executar diretamente, `chmod +x start.sh` e `./start.sh`. Execute como o usuário do servidor, não como root. O script pode usar sudo para instalar dependências ausentes.

### Comandos auxiliares

| Operação | Windows | Linux |
| --- | --- | --- |
| Atualizar e iniciar | `start.bat` | `bash start.sh` |
| Consultar versão sem instalar runtime | `start.bat --check` | `bash start.sh --check` |
| Atualizar sem iniciar | `start.bat --update-only` | `bash start.sh --update-only` |
| Restaurar último backup sem iniciar | `start.bat --rollback` | `bash start.sh --rollback` |
| Passar argumentos ao ArcaneMP | `start.bat --port 28015` | `bash start.sh --port 28015` |

Os comandos auxiliares também preparam as dependências do inicializador se necessário. Use `stop` no console do servidor antes de atualizar ou restaurar. O bloqueio não detecta instâncias executadas diretamente fora do inicializador.

## Arquivos atualizados

| Windows (`server/`) | Linux (`server-linux/`) |
| --- | --- |
| `ArcaneMPServer.exe` | `ArcaneMPServer` |
| `crashpad_handler.exe` | `crashpad_handler` |
| `libnode.dll` | `libnode.so` ou `libnode.so.<versão>` |

A lista aceita a mudança de versão da biblioteca Linux sem fixar um número específico. Bibliotecas antigas não são apagadas automaticamente. Se um pacote oficial acrescentar arquivos de runtime desconhecidos, a atualização será interrompida para revisão do atualizador.

O atualizador não substitui `server.json`, `resources/`, `data/`, `logs/`, `node_modules/`, `.git/`, scripts, gamemodes ou banco de dados. A pasta `client/` jamais é instalada; no fallback de download completo ela poderá ser transferida como parte do ZIP, mas não extraída.

## Configuração

O arquivo `updater/config.json` é fornecido com valores iniciais:

```json
{
  "autoUpdate": true,
  "initialVersion": null,
  "approvedVersion": null,
  "startOfflineOnApiError": false,
  "allowFullZipFallback": true,
  "maxBackups": 5,
  "timeoutSeconds": 30,
  "downloadRetries": 3
}
```

| Opção | Descrição |
| --- | --- |
| `autoUpdate` | Instala automaticamente a última versão antes de iniciar. `false` inicia com o runtime existente. |
| `initialVersion` | Versão local conhecida antes da primeira execução (ex.: `"1.18.2"`). Deixe `null` se não souber; o primeiro uso instalará a versão disponível. |
| `approvedVersion` | Permite instalar somente a versão informada; `null` aceita a última versão. Não baixa versões históricas. |
| `startOfflineOnApiError` | Permite usar o runtime local se a consulta à API falhar; não ignora erros de instalação. |
| `allowFullZipFallback` | Autoriza baixar o ZIP completo quando HTTP Range não está disponível. |
| `maxBackups` | Quantidade de backups de runtime mantidos. |
| `timeoutSeconds` | Timeout de rede por operação. |
| `downloadRetries` | Número de tentativas em operações de download com retry. |

A versão instalada pelo atualizador é registrada em `updater/version.json`. Não altere esse arquivo manualmente. `approvedVersion` não faz downgrade; se a versão aprovada já estiver instalada, uma release mais nova não aprovada é ignorada.

## Backups e rollback

Antes de trocar os binários, o atualizador cria um backup em `backups/arcane-runtime/pre-*/`. Se ocorrer erro ao substituir arquivos, ele tenta restaurar a versão anterior. Uma transação interrompida é recuperada na próxima execução. Erros não resolvidos impedem o startup.

Para voltar manualmente à última versão, pare o servidor, execute `--rollback` e configure `autoUpdate` como `false` antes de iniciar novamente, evitando reinstalar a release mais recente. A instalação inicial em pasta vazia também cria um manifesto de backup; restaurá-lo remove os binários recém-instalados.

**Atenção:** rollback de runtime não é backup do banco de dados nem garante compatibilidade com scripts ou migrações do Foundations. O atualizador não testa se a nova versão realmente inicia ou se os jogadores conseguem conectar. Faça backups completos e teste em homologação antes de disponibilizar uma release em produção.

## Como funciona a API

```text
GET https://api.mafiahub.dev/mods/hogwarts-mp/releases/latest
GET https://api.mafiahub.dev/mods/hogwarts-mp/releases/latest/download
```

O slug histórico do ArcaneMP é `hogwarts-mp`. O endpoint de download redireciona para uma URL temporária. O atualizador consulta a versão antes e depois da extração, valida a estrutura do ZIP e os CRCs dos arquivos extraídos. Quando há pasta versionada, valida também seu sufixo de versão. Para ZIP sem pasta versionada, a identidade depende da API e da resposta HTTP. CRC não é assinatura criptográfica do pacote ArcaneMP; a origem é a API HTTPS oficial e seus redirecionamentos. O bootstrap do Python usa SHA-256 fixado a partir da página oficial da release.

## Solução de problemas

- **API/CDN indisponível:** execute novamente; se quiser permitir startup offline com runtime existente, ajuste `startOfflineOnApiError`.
- **Acesso negado:** confirme as permissões da pasta e se o servidor está parado; não execute o servidor como administrador/root por padrão.
- **GLIBC incompatível:** use uma distribuição atual recomendada pela documentação do ArcaneMP.
- **Versão ou estrutura desconhecida:** não force a instalação; revise o log e abra uma issue com o erro e o sistema operacional.
- **Erro do Python portátil:** confira internet, permissões e o log; se o cache local estiver corrompido, remova apenas `updater/python-3.14.11-amd64/` e execute novamente.
- **Servidor inicia mas resources falham:** confira a compatibilidade do Foundations e seus recursos customizados; o atualizador não os atualiza.

## Publicação e contribuição

Publique somente os arquivos do atualizador, este README e os testes. Nunca envie para um repositório público `server.json`, tokens, `.env`, dados dos jogadores, backups, executáveis do jogo ou caches do Python. O projeto não redistribui binários do ArcaneMP ou do Python. O mantenedor deve escolher uma licença antes de distribuir o código como open source.

Testes locais, sem baixar o ArcaneMP:

```bash
python3 -m unittest discover -s tests -v
```

## Referências

- [Documentação oficial — hospedagem de servidor](https://docs.arcane.mp/guides/hosting-a-server/run-a-server/)
- [ArcaneMP Server API](https://docs.arcane.mp/reference/server/)
- [MafiaHub Framework](https://github.com/MafiaHub/Framework)
- [LatchAdmin — referência pública dos endpoints](https://github.com/heylatch/latchadmin/blob/main/internal/release/release.go)
- [Python 3.14.11 — distribuição oficial e checksum](https://www.python.org/downloads/release/python-31411/)

Projeto independente da comunidade Travessa do Tranco.
