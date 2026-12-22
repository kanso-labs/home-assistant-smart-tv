# Plano: uma integração local de Smart TV Samsung para o Home Assistant, escrita do zero

- **Status:** aprovado pelo Rodrigo em 2026-12-22, com todas as recomendações
  como estão escritas ([seção 20](#20-perguntas-em-aberto-para-o-rodrigo)). Só
  planejamento: ainda não existe código da integração.
- **Data:** 2026-12-22.
- **Repositório:**
  [`kanso-labs/home-assistant-smart-tv`](https://github.com/kanso-labs/home-assistant-smart-tv)
  (público, vazio, branch `main`; transferido para a organização `kanso-labs` em
  2026-12-22).
- **Primeiro alvo:** Samsung QN65Q70CAGXZD (QLED Q70C de 2023, Tizen), ligada
  por cabo.
- **Integração de referência lida para este plano:**
  [TheFab21/ha-samsungtv-smart na tag 9.19.0](https://github.com/TheFab21/ha-samsungtv-smart/tree/9.19.0),
  a versão instalada no Home Assistant do Rodrigo.
- **Também levantadas:** as outras integrações e bibliotecas para TVs Samsung
  encontradas no GitHub, no catálogo do Marketplace e no fórum da comunidade
  ([seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma)).

## Índice

1. [Resumo](#1-resumo)
2. [O que foi lido e como as fontes são citadas](#2-o-que-foi-lido-e-como-as-fontes-são-citadas)
3. [Objetivos e não objetivos](#3-objetivos-e-não-objetivos)
4. [Licenciamento e regras de clean room](#4-licenciamento-e-regras-de-clean-room)
5. [O que vem do upstream e o que é trabalho próprio do fork](#5-o-que-vem-do-upstream-e-o-que-é-trabalho-próprio-do-fork)
6. [Outras integrações: o que aproveitar de cada uma](#6-outras-integrações-o-que-aproveitar-de-cada-uma)
7. [Inventário de recursos do fork: manter, depois, descartar](#7-inventário-de-recursos-do-fork-manter-depois-descartar)
8. [A primeira TV-alvo](#8-a-primeira-tv-alvo)
9. [Fatos de protocolo que servem de base para a implementação](#9-fatos-de-protocolo-que-servem-de-base-para-a-implementação)
10. [Arquitetura](#10-arquitetura)
11. [Fluxo de configuração, opções, reconfiguração, reautenticação, descoberta](#11-fluxo-de-configuração-opções-reconfiguração-reautenticação-descoberta)
12. [Entidades e nomes](#12-entidades-e-nomes)
13. [Ações (serviços)](#13-ações-serviços)
14. [Diagnósticos e reparos](#14-diagnósticos-e-reparos)
15. [Estratégia de testes](#15-estratégia-de-testes)
16. [Estrutura do repositório, ferramentas, CI e releases](#16-estrutura-do-repositório-ferramentas-ci-e-releases)
17. [Meta da escala de qualidade por marco](#17-meta-da-escala-de-qualidade-por-marco)
18. [Marcos e pull requests](#18-marcos-e-pull-requests)
19. [Riscos](#19-riscos)
20. [Perguntas em aberto para o Rodrigo](#20-perguntas-em-aberto-para-o-rodrigo)
21. [Referências](#21-referências)

## 1. Resumo

Escrevemos uma integração do Home Assistant pequena e só local para TVs Samsung
com Tizen, a partir de um repositório vazio, sem copiar nada da integração em
uso hoje. A integração em uso é um fork que muda rápido (475 releases em cerca
de nove meses, perto de 38.500 linhas de Python). Para a TV do Rodrigo, o valor
dele se resume a uma coisa que a integração `samsungtv` do próprio Home
Assistant não faz: **ligar a TV**, pelo serviço JSON-RPC _IP Control_ da
Samsung, na porta 1516. O core não tem um jeito próprio de ligar a TV (depende
de Wake-on-LAN ou de uma automação do usuário; veja
[a documentação da integração](https://www.home-assistant.io/integrations/samsungtv/)
e a
[issue 166226 do core](https://github.com/home-assistant/core/issues/166226)), e
o Wake-on-LAN não desperta esta TV.

O plano em um parágrafo: uma entrada de configuração por TV; nossos próprios
clientes de protocolo em asyncio (REST na 8001, IP Control na 1516, depois o
WebSocket do controle remoto na 8002 e o canal WebSocket de "configurações
rápidas"), **sem dependências de terceiros**; um `DataUpdateCoordinator` que é o
dono do estado da TV; entidades enxutas; tokens de emparelhamento na entrada de
configuração; capacidades aprendidas em um `Store`; traduções em inglês e em
português do Brasil; testes que rodam contra uma TV falsa roteirizada, montada
com nossas próprias capturas; as ferramentas e o fluxo de release da Kanso Labs,
já usados em
[kanso-labs/home-assistant-robot-vacuum-map](https://github.com/kanso-labs/home-assistant-robot-vacuum-map).

Seis marcos, cada um formado por um conjunto de pull requests pequenas:

| Marco | Release | O que o Rodrigo recebe                                                                                                                              |
| ----- | ------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| M0    | nenhuma | Ferramentas do repositório, CI e um script de captura executado na TV real                                                                          |
| M1    | v0.1.0  | Ligar e desligar, estado de energia, volume, mudo, entradas HDMI, teclas básicas do controle remoto, diagnósticos                                   |
| M2    | 0.x     | Controle remoto completo (todas as teclas, tecla mantida pressionada, texto), lista de aplicativos, abertura de aplicativos, aplicativo em execução |
| M3    | 0.x     | Modo de imagem, luz de fundo e outros controles de imagem, saída de som, botão de reiniciar                                                         |
| M4    | 0.x     | Canal de configurações rápidas: os nomes que a própria TV dá às entradas, ícones dos aplicativos, modo de som, modo de jogo                         |
| M5    | v1.0.0  | Descoberta, reparos, documentação completa, níveis Ouro e Platina da escala de qualidade em autoavaliação                                           |

Dois números de versão são escolhidos: v0.1.0 e v1.0.0. Entre eles, o fluxo de
release da organização gera uma release em todo dia que tiver um `feat` ou um
`fix` mesclado. Por isso M2 a M4 chegam como uma série de releases 0.x
([seção 16.5](#165-releases-e-versões)).

**O que o levantamento das outras integrações acrescentou**
([seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma)). O IP Control
não é mais só do fork: ao longo de 2026, pelo menos cinco outros projetos
escreveram um cliente para ele, e uma pull request acrescenta um à biblioteca
que o core usa, com o objetivo declarado de levá-lo para a `samsungtv` do core
([risco R15](#19-riscos)). Cada projeto contribuiu com algo, listado na
[seção 7.9](#79-o-que-o-levantamento-acrescenta), e duas descobertas mudaram o
desenho:

- **O emparelhamento é tratado como exclusivo.** Quatro projetos relatam TVs que
  guardam um único token de IP Control, de modo que um novo emparelhamento
  desconecta o controlador anterior. Se a Q70C for uma delas, emparelhar
  qualquer coisa nova tiraria a TV do fork, a única coisa que a liga hoje.
  Enquanto isso não for medido (item V17), nada emparelha: o script de captura e
  nossa entrada de teste começam com o token que o fork já tem, o que torna os
  testes e a virada reversíveis ([Q17](#20-perguntas-em-aberto-para-o-rodrigo)).
- **O certificado da TV é fixado** quando a entrada é configurada, e o token não
  é enviado a nenhum outro certificado
  ([seção 10.3](#103-clientes-de-protocolo)).

As decisões que dependem do Rodrigo estão na
[seção 20](#20-perguntas-em-aberto-para-o-rodrigo). Três bloqueiam a primeira
pull request: o **domínio e o nome** da integração (recomendado: `smart_tv` e
"Smart TV", seguindo o nome do repositório); o **onboarding deste repositório na
organização** (ele chegou à `kanso-labs` em 2026-12-22 com as configurações
padrão do GitHub: sem ruleset de branch, sem projeto, fora da lista do Renovate;
os passos estão na [seção 16.7](#167-padrões-da-organização-e-onboarding)); e a
**permissão para testes supervisionados na TV real**, incluindo um teste de uma
noite em modo de espera, que decide se ligar a TV é mesmo confiável (veja o
[risco R1](#19-riscos)). Uma quarta bloqueia o primeiro passo que fala com a TV:
**reutilizar o token do fork ou emparelhar de novo**
([Q17](#20-perguntas-em-aberto-para-o-rodrigo); recomendado: reutilizar). A
**licença** é o texto MIT da organização, a confirmar.

## 2. O que foi lido e como as fontes são citadas

### 2.1 A integração em uso (fork, tag 9.19.0, commit `3f5c388`, 2026-12-20)

Clonada com `gh repo clone` em uma pasta temporária fora deste repositório e
lida do disco. Nada dela foi copiado para cá.

- **Lido por inteiro:** todos os módulos Python de
  `custom_components/samsungtv_smart/` (28.396 linhas) e de `api/` (10.097
  linhas); `manifest.json`, `hacs.json`, `services.yaml`, `strings.json`,
  `translations/pt-BR.json` e uma comparação chave a chave dos 36 arquivos de
  tradução; `README.md`, `LICENSE`, `CLAUDE.md`, `info.md`, `SECURITY.md`, os
  arquivos de requirements, tudo o que fica em `.github/`;
  [`IP_Control_Protocol_Reference.md`](https://github.com/TheFab21/ha-samsungtv-smart/blob/9.19.0/IP_Control_Protocol_Reference.md);
  toda a pasta `notes/` (capturas ao vivo de cinco modelos);
  `Savant_MU6070_IP_Profile_Catalogue.md`; todas as notas de versão guardadas no
  repositório e as notas das 84 releases da linha 9.x no GitHub; `docs/`,
  `tools/`, `scripts/`; a configuração de lint e de desenvolvimento;
  `Frame_Art.md`; os dois arquivos `conftest.py` dos testes.
- **Testes:** a docstring e os nomes dos testes dos 184 módulos de teste foram
  extraídos e lidos; os 77 módulos que não tratam de arte da Frame nem de
  SmartThings foram lidos com as docstrings completas, porque elas guardam
  observações ao vivo, com data, por modelo de TV. O corpo dos testes não foi
  lido linha a linha.
- **Lido por alto, não linha a linha** (tudo isso cai em "descartar" mais
  abaixo): `Frame_Art_Automations.md`, `Frame_Art_Gallery.md`,
  `examples/frame_art/`, os dois cartões do Lovelace em `www/`,
  `logo_paths.json`, os testes em JavaScript, o corpo dos testes de arte da
  Frame e de SmartThings, e os SVGs da marca.

### 2.2 Upstreams, lidos por alto

- [ollo69/ha-samsungtv-smart](https://github.com/ollo69/ha-samsungtv-smart) (a
  origem do fork; último commit de 2026-05-26, versão 0.14.5).
- A
  [integração `samsungtv`](https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/samsungtv)
  do core do Home Assistant, na 2026.12.3 e no `dev`.
- [xchwarze/samsung-tv-ws-api](https://github.com/xchwarze/samsung-tv-ws-api)
  (`samsungtvws` 3.0.7 no PyPI) e a
  [pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236),
  ainda aberta, que acrescenta um cliente assíncrono de IP Control.

### 2.3 Outras integrações e bibliotecas, levantadas

Acrescentado em 2026-12-22, a pedido do dono do projeto. Outros catorze projetos
foram clonados na pasta temporária e lidos pelos READMEs, pela documentação,
pelos manifestos, pelas ferramentas e pelo início dos módulos principais; cerca
de uma dúzia de outros foi vista só pelos dados do repositório e pelo README.
Eles foram encontrados com catorze buscas no GitHub, pelo catálogo do
Marketplace e por buscas na web e no fórum. A lista, o que cada um faz e o que
aproveitamos de cada um estão na
[seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma). Deles também nada
foi copiado para cá.

### 2.4 Documentação do Home Assistant

A documentação para desenvolvedores do Home Assistant mudou de lugar em 2026: o
repositório por trás de `developers.home-assistant.io` foi arquivado em
2026-10-16, e a documentação agora fica em
<https://contributors.home-assistant.io>. Toda citação da documentação para
desenvolvedores do Home Assistant, daqui em diante, aponta para lá. Quando um
fato importa e a documentação é recente, ele também foi conferido no
código-fonte do core, na tag 2026.12.3 (a versão estável atual, de 2026-12-19).

### 2.5 A TV

Um único `GET http://<tv>:8001/api/v2/` sem autenticação, em 2026-12-22, com a
TV ligada. Nenhum comando foi enviado e nada foi emparelhado. Os identificadores
da resposta (UUID do dispositivo, endereço MAC) ficaram de fora deste arquivo de
propósito.

### 2.6 A organização Kanso Labs

Lido em 2026-12-22, depois que o repositório foi transferido para a organização:

- [`kanso-labs/.github`](https://github.com/kanso-labs/.github#readme): o
  README, `CONVENTIONS.md`, `PROJECTS.md`, `labels.yaml`, o preset compartilhado
  do Renovate, os arquivos de saúde da comunidade (community health files) e os
  templates de issue e de pull request.
- [`kanso-labs/actions`](https://github.com/kanso-labs/actions#readme) na
  v4.9.1: as seções do README de cada workflow reutilizável que este repositório
  vai chamar.
- O `config.js` de `kanso-labs/renovate` e as páginas de engenharia em
  [docs.kansolabs.org](https://docs.kansolabs.org/engineering/commits-and-releases).
- [`kanso-labs/home-assistant-robot-vacuum-map`](https://github.com/kanso-labs/home-assistant-robot-vacuum-map)
  na v0.14.1: todos os workflows e arquivos de configuração, e o `AGENTS.md`.
- Pela API do GitHub, só para leitura: as configurações, os rulesets, as labels
  e os nomes dos segredos visíveis deste repositório e daquele, além dos
  projetos e dos tipos de issue da organização.

Nada foi alterado na organização.

### 2.7 Convenções de citação

- O link é dado onde uma afirmação aparece pela primeira vez.
- Um projeto citado na
  [seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma) recebe o link
  lá; as seções seguintes só dão o nome do projeto.
- "Fork" sempre quer dizer TheFab21/ha-samsungtv-smart na tag 9.19.0. O que se
  tira dele são fatos de protocolo e comportamento observado de TVs, com o
  modelo da TV citado quando o fork o cita.
- **"A verificar (Vn)"** marca algo ainda não observado na Q70C. A lista está na
  [seção 15.5](#155-lista-de-verificações-ao-vivo-na-q70c).

## 3. Objetivos e não objetivos

### 3.1 Objetivos

1. **Só controle local.** Sem conta na nuvem, sem SmartThings, sem serviço web
   externo em tempo de execução.
2. **Energia que funciona na Q70C:** ligar, desligar e um estado de energia
   verdadeiro, sem Wake-on-LAN.
3. **Pequena e testada.** Todo comportamento é coberto por um teste que roda
   contra uma TV falsa; a TV real só é necessária para o checklist manual.
4. **As convenções atuais do Home Assistant, não as do ano passado:** fluxo de
   configuração, `entry.runtime_data`, `DataUpdateCoordinator`,
   `has_entity_name` com chaves de tradução, reautenticação, reconfiguração,
   diagnósticos, reparos, exceções traduzidas, tipagem estrita e as regras da
   [Integration Quality Scale](https://contributors.home-assistant.io/core/quality-scale/)
   (a escala de qualidade de integrações) como checklist.
5. **A convenção de nomes do Rodrigo:** nomes de entidade relativos ao
   dispositivo; as duas entidades principais continuam sendo `media_player.tv` e
   `remote.tv`, para que as automações "Luzes da TV" sigam funcionando.
6. **Inglês e português do Brasil**, os dois completos, em toda release.
7. **Instalável pelo Marketplace do Home Assistant** como repositório
   personalizado.
8. **As regras da casa da Kanso Labs:** conventional commits, merges com squash,
   release-please, versões fixadas exatas, chaves em ordem alfabética, Prettier,
   ruff.
9. **Zero dependências.** A integração usa só o que o Home Assistant já traz
   (`aiohttp`); veja a [seção 10.3](#103-clientes-de-protocolo).

### 3.2 Não objetivos

- Um fork ou um port. Nenhum código, tradução, arquivo de captura, logotipo ou
  teste é tirado do fork ou dos upstreams dele.
- SmartThings, de qualquer forma. A API dele exige um plano pago (planos a
  partir de 2026-11-04, chaves sem plano desativadas em 2026-12-15, segundo as
  notas de versão do fork e um
  [tópico da comunidade](https://community.home-assistant.io/t/smartthings-charging-for-api-access-as-of-december-15th-2026/1032782)),
  e o Rodrigo não tem um.
- O Modo Arte da The Frame: envio de obras, molduras (mattes), apresentações de
  slides, galerias, miniaturas, identificação de obras com modelos de linguagem,
  cartões do Lovelace.
- Logotipos de canais e de aplicativos vindos da internet, logotipos de
  terceiros embutidos.
- TVs anteriores a 2016 (Tizen com a API WebSocket) e as séries H e J de
  2014/2015, com o protocolo de PIN criptografado; a `samsungtv` do core cobre
  essas.
- Paridade de recursos com o fork. A régua é a paridade com o que o Rodrigo usa.
- Um agente ou aplicativo instalado na TV, o Modo Desenvolvedor ou uma conta
  Samsung. Várias outras integrações seguem esse caminho
  ([seção 6.5](#65-o-que-deixamos-de-fora-de-propósito)).
- Inclusão no core do Home Assistant. O core não aceita integrações novas desde
  2026-12-01
  ([post do blog](https://contributors.home-assistant.io/blog/2026/12/01/new-integrations-go-to-the-marketplace/)).

## 4. Licenciamento e regras de clean room

### 4.1 Quais são as licenças

| Projeto                             | Licença declarada                                                                                                                                                                            | Observações                                                                                                                                                                                                                                                                                                        |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| TheFab21/ha-samsungtv-smart         | O `LICENSE` é Apache-2.0 (o modelo, sem o titular dos direitos preenchido); o badge e o rodapé do README dizem "LGPL v2.1"                                                                   | `api/samsungws.py` e `api/shortcuts.py` trazem cabeçalhos LGPL (Xchwarze 2019, Ollo69 2020); `api/art.py` traz `SPDX-License-Identifier: LGPL-3.0`. O repositório é, portanto, uma mistura de arquivos Apache-2.0 e LGPL, com declarações contraditórias sobre qual delas vale. Não é um objeto de fork do GitHub. |
| ollo69/ha-samsungtv-smart           | Apache-2.0                                                                                                                                                                                   | O mesmo módulo WebSocket com cabeçalho LGPL.                                                                                                                                                                                                                                                                       |
| xchwarze/samsung-tv-ws-api          | LGPL-3.0                                                                                                                                                                                     | A biblioteca da qual a integração do core depende.                                                                                                                                                                                                                                                                 |
| home-assistant/core                 | Apache-2.0                                                                                                                                                                                   |                                                                                                                                                                                                                                                                                                                    |
| O conhecimento de protocolo do fork | Parte vem de capturas ao vivo; parte, segundo o próprio fork, de firmware da Samsung descompilado e de um aplicativo SmartThings descompilado; traduções geradas a partir de DLLs da Samsung | Os fatos podem ser usados. Os artefatos derivados (arquivos de tradução, trechos de descompilação) não são nossos para copiar.                                                                                                                                                                                     |

### 4.2 O que "do zero" significa aqui

O direito autoral protege a expressão (código-fonte, texto, arquivos de
tradução, imagens), não fatos nem ideias. Como uma TV responde em uma porta,
quais nomes de método JSON-RPC ela aceita, o que cada código de erro quer dizer,
quanto tempo ela leva para entrar em modo de espera: isso são fatos sobre um
aparelho, e podemos aprendê-los com a documentação e as capturas de qualquer
pessoa. Não podemos copiar código. E, com um repositório cujas declarações de
licença se contradizem, "citações pequenas não têm problema" não é uma posição
que queremos defender. Portanto:

1. **Nenhum código é copiado nem traduzido linha a linha** do fork, do
   repositório do ollo69, do `samsungtvws` ou do core do Home Assistant. Isso
   inclui testes, fixtures de teste, `services.yaml`, `strings.json` e todos os
   arquivos de tradução.
2. **Este plano e um documento de protocolo são a única ponte.** A etapa de
   planejamento leu o fork e anotou, com palavras próprias, o comportamento e os
   fatos de protocolo. A implementação é escrita a partir da
   [seção 9](#9-fatos-de-protocolo-que-servem-de-base-para-a-implementação), do
   `docs/protocol.md` (a ser escrito no M0, com nossas próprias capturas) e da
   documentação oficial do Home Assistant. Quem implementar, pessoa ou agente,
   **não** abre o código-fonte do fork enquanto escreve o nosso. O `AGENTS.md`
   do repositório registra essa regra.
3. **Todo fato que importa é verificado de novo na nossa TV.** As observações do
   fork vêm de outros modelos, na maioria Frames. Nossas fixtures são nossas
   próprias capturas da Q70C, sanitizadas.
4. **Para modelos que não temos,** uma fixture é um arquivo pequeno, escrito à
   mão, que codifica um fato documentado (um nome de campo, um valor, um código
   de erro), com a fonte e a data em um comentário ao lado do teste. Nunca é a
   cópia de um arquivo de captura.
5. **As traduções são escritas do zero.** Os termos em português vêm dos menus
   da própria TV, como o Rodrigo os vê, e não do `pt-BR.json` do fork.
6. **Nenhuma marca registrada da Samsung ou do Home Assistant como nossa imagem
   de marca.** O Marketplace proíbe imagens com a marca do Home Assistant
   ([guia de integrações do Marketplace](https://contributors.home-assistant.io/marketplace/guides/integrations/));
   desenhamos um ícone neutro de TV.
7. **Nossa licença:** MIT, em `LICENSE.md`. Todo repositório da `kanso-labs`
   traz o mesmo texto MIT, "Copyright (c) 2026 Kanso Labs", byte a byte
   ([README da organização](https://github.com/kanso-labs/.github#what-this-is)).
   O precedente acrescenta, acima dessa linha, as linhas de copyright dos
   autores do upstream dele; um trabalho feito do zero não tem nenhuma a
   acrescentar, o que é mais um motivo para as regras de clean room acima
   importarem (a confirmar; veja a
   [pergunta Q3](#20-perguntas-em-aberto-para-o-rodrigo)).

### 4.3 Depender do `samsungtvws` seria legal, e mesmo assim não dependemos

Usar uma biblioteca LGPL como dependência instalada não afeta a nossa licença; o
core faz exatamente isso. O motivo para escrever nossos próprios clientes é
técnico e está na [seção 10.3](#103-clientes-de-protocolo).

## 5. O que vem do upstream e o que é trabalho próprio do fork

| Área                                                            | ollo69 (upstream do fork)                                     | Fork TheFab21 9.19.0                                                                                                                                       | `samsungtv` do core do Home Assistant 2026.12                                                                                   |
| --------------------------------------------------------------- | ------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| Tamanho                                                         | cerca de 6.300 linhas; plataformas `media_player`, `remote`   | cerca de 38.500 linhas; oito plataformas; 475 releases desde 2026-03-30                                                                                    | cerca de 2.800 linhas; `media_player`, `remote`; nível Platina na escala de qualidade                                           |
| WebSocket do controle remoto (teclas, aplicativos)              | sim, threads com `websocket-client` (módulo derivado de LGPL) | o mesmo módulo, ampliado                                                                                                                                   | sim, pelo `samsungtvws[async,encrypted]==3.0.7`                                                                                 |
| Informações do dispositivo e status dos aplicativos por REST    | sim                                                           | sim                                                                                                                                                        | sim; estado de energia pelo `PowerState` do REST, quando a TV o informa                                                         |
| Ligar                                                           | Wake-on-LAN, SmartThings                                      | acrescenta o `powerOn` do IP Control                                                                                                                       | não liga por conta própria; gatilho `samsungtv.turn_on` para uma automação do usuário, Wake-on-LAN implícito obsoleto           |
| Desligar                                                        | `KEY_POWER`                                                   | `powerOff` do IP Control com confirmação, depois alternativas de reserva                                                                                   | `KEY_POWER`                                                                                                                     |
| **IP Control (JSON-RPC, 1516/1515)**                            | não                                                           | **próprio do fork:** cliente, emparelhamento, energia, sondagem de estado, configurações de imagem e som, fila e circuit breaker                           | não; nenhum foi proposto ao core ainda, mas um está sendo preparado ([seção 6.2](#62-as-ideias-e-onde-elas-entram-neste-plano)) |
| **Canal de configurações rápidas (`com.samsung.tv.mobilebff`)** | não                                                           | **próprio do fork:** entradas com os nomes da TV, aplicativos da tela inicial e seus ícones, modo de som, dez configurações rápidas, notificações por push | não                                                                                                                             |
| Volume                                                          | UPnP                                                          | IP Control primeiro, UPnP como reserva                                                                                                                     | UPnP pelo `async-upnp-client`                                                                                                   |
| SmartThings                                                     | token de acesso pessoal                                       | OAuth2, vínculo com a entrada `smartthings` do core                                                                                                        | integração separada do core                                                                                                     |
| Modo Arte da Frame                                              | não                                                           | **próprio do fork**, muito grande (API de arte, câmera, 27 serviços, envio de imagens, cartões)                                                            | não                                                                                                                             |
| Descoberta                                                      | não                                                           | não                                                                                                                                                        | SSDP, DHCP, zeroconf                                                                                                            |
| Reautenticação                                                  | não                                                           | só para o SmartThings                                                                                                                                      | sim                                                                                                                             |
| Diagnósticos                                                    | básicos                                                       | ampliados                                                                                                                                                  | sim                                                                                                                             |
| Testes                                                          | poucos                                                        | cerca de 750; a maioria inspeciona o texto do código-fonte em vez de rodar a integração                                                                    | completos, com as fixtures do Home Assistant                                                                                    |
| Traduções                                                       | várias                                                        | 36 arquivos, 5 completos; o `pt-BR` tem 324 das 504 chaves, e 60 delas ainda estão em inglês                                                               | todas, pelo Lokalise                                                                                                            |

O IP Control não é só do fork. Uma biblioteca pequena já o falava em 2025
(`pysamsungtv`), ao longo de 2026 pelo menos cinco outros projetos escreveram um
cliente para ele, e uma pull request que acrescenta um à biblioteca da qual o
core depende está aberta desde 2026-11-19. Eles são comparados na
[seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma), que também reúne
os fatos que eles relatam de forma independente do fork.

**Consequência para nós.** O que o Rodrigo precisa e o core não tem é o IP
Control e, mais adiante, o canal de configurações rápidas. Os dois são
protocolos pequenos, e os dois agora são descritos por várias fontes
independentes. Tudo o que é grande no fork (SmartThings, arte da Frame,
logotipos, cartões) está fora do nosso escopo.

## 6. Outras integrações: o que aproveitar de cada uma

Acrescentado em 2026-12-22, a pedido do dono do projeto: além da integração em
uso, olhar todas as outras integrações e bibliotecas para TVs Samsung que
conseguirmos encontrar e aproveitar a melhor ideia de cada uma.

**Como foram encontrados.** Catorze buscas de repositórios no GitHub (146
repositórios distintos), o catálogo do Marketplace (6.688 repositórios de
integrações em 2026-12-22, dez deles para TVs Samsung) e buscas na web e no
fórum da comunidade por controle local sem SmartThings, IP Control na porta
1516, as interfaces WebSocket e REST nas portas 8001 e 8002, DIAL, UPnP e Modo
Arte.

**Como foram lidos.** Os projetos da tabela foram clonados em uma pasta
temporária fora deste repositório. De cada um: o README, a pasta de
documentação, o manifesto e os arquivos de ferramentas, o tamanho do código e
dos testes, e as docstrings e os comentários no início dos módulos principais.
Não foram lidos linha a linha. Estrelas, datas e licenças vêm da API do GitHub
em 2026-12-22.

**A regra de clean room da [seção 4](#4-licenciamento-e-regras-de-clean-room)
vale sem mudanças.** Aproveitamos ideias e fatos sobre como as TVs se comportam.
Nenhum código, teste, fixture, tradução ou texto de documentação é copiado de
nenhum desses projetos, seja qual for a licença. Três deles não têm nenhum
arquivo de licença, o que significa que todos os direitos são reservados.

### 6.1 Comparação

| Projeto                                                                                                                           | O que faz                                                                                                                                                  | Protocolos                                                                                                                                                                                                                                        | Situação em 2026-12-22                                                                                                                                                                                                                                                                                                                                       | Licença                                               | Qualidade do código                                                                                                                                                                                                                             | Aproveitar                                                                                                                                                                                                                                                        | Evitar                                                                                                                                                                                          |
| --------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| [`samsungtv` do core do Home Assistant](https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/samsungtv) | A integração nativa: reprodutor de mídia e controle remoto para TVs Tizen, com descoberta, reautenticação e diagnósticos                                   | REST 8001; WebSocket do controle remoto nas portas 8001 e 8002, e o protocolo criptografado dos aparelhos de 2014 e 2015, pelo `samsungtvws`; UPnP para o volume                                                                                  | Mantida no core; cerca de 2.800 linhas; nível Platina na escala de qualidade                                                                                                                                                                                                                                                                                 | Apache-2.0                                            | A referência para as convenções do Home Assistant; testes completos sobre as fixtures do Home Assistant                                                                                                                                         | Os matchers de descoberta; o estado de energia pelo REST, sem abrir um WebSocket para uma TV adormecida; as entidades continuam disponíveis enquanto existe um caminho para ligar; o `quality_scale.yaml`                                                         | Não liga por conta própria, desliga por uma tecla de alternância, ainda sem IP Control                                                                                                          |
| [xchwarze/samsung-tv-ws-api](https://github.com/xchwarze/samsung-tv-ws-api) (`samsungtvws` 3.0.7)                                 | A biblioteca Python por trás da integração do core: teclas, aplicativos, REST, arte da Frame, emparelhamento criptografado                                 | Os mesmos do core; IP Control só na [pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236), ainda aberta                                                                                                                      | 470 estrelas; último push em 2026-12-01; a pull request está aberta desde 2026-11-19                                                                                                                                                                                                                                                                         | LGPL-3.0                                              | Madura; clientes síncrono e assíncrono lado a lado; traz o `websocket-client` e o `requests`                                                                                                                                                    | As observações na discussão da pull request (veja a 6.3)                                                                                                                                                                                                          | A dependência ([seção 10.3](#103-clientes-de-protocolo))                                                                                                                                        |
| [ollo69/ha-samsungtv-smart](https://github.com/ollo69/ha-samsungtv-smart)                                                         | A origem da integração em uso: reprodutor de mídia e controle remoto com os aplicativos como fontes, sequências de teclas, logotipos, SmartThings opcional | WebSocket do controle remoto em threads, REST, UPnP, Wake-on-LAN, nuvem do SmartThings                                                                                                                                                            | 691 estrelas; último push em 2026-05-26 (0.14.5); está no catálogo                                                                                                                                                                                                                                                                                           | Apache-2.0, com um módulo WebSocket de cabeçalho LGPL | Cerca de 6.300 linhas, threads, quase nenhum teste, opções digitadas como dicionários                                                                                                                                                           | O que os usuários esperam do produto: aplicativos na lista de fontes, `play_media` para aplicativos, envio de teclas                                                                                                                                              | Threads, opções em texto livre, SmartThings, logotipos vindos da internet                                                                                                                       |
| [TheFab21/ha-samsungtv-smart](https://github.com/TheFab21/ha-samsungtv-smart) (em uso)                                            | Veja a [seção 5](#5-o-que-vem-do-upstream-e-o-que-é-trabalho-próprio-do-fork) e a [seção 7](#7-inventário-de-recursos-do-fork-manter-depois-descartar)     | Acrescenta o IP Control e o canal de configurações rápidas                                                                                                                                                                                        | 182 estrelas; 475 releases em nove meses; fora do catálogo                                                                                                                                                                                                                                                                                                   | Apache-2.0 e LGPL, contraditórias                     | Cerca de 38.500 linhas; testes, na maioria, sobre o texto do código-fonte                                                                                                                                                                       | A referência de protocolo e as notas por modelo, como fatos; a prioridade das requisições; o circuit breaker; o desligamento com três resultados possíveis                                                                                                        | O tamanho, um cliente por entidade, SmartThings, arte da Frame                                                                                                                                  |
| [mbillow/localthings](https://github.com/mbillow/localthings)                                                                     | Controle local de cerca de vinte tipos de aparelho Samsung, entre eles TVs, pelo protocolo que o SmartThings usa na rede local                             | OCF (CoAP sobre DTLS) com uma credencial de um emparelhamento SmartThings já existente; SSDP; Wake-on-LAN                                                                                                                                         | 1.992 estrelas; criado em 2026-06-30; 0.42.0 em 2026-12-17; pushes diários; está no catálogo                                                                                                                                                                                                                                                                 | MIT                                                   | O maior e o mais bem testado: 46.000 linhas, 81.000 linhas de testes, 345 fixtures de aparelhos reais, `pytest-homeassistant`; mas um coordenador de 5.500 linhas                                                                               | O "alive" do SSDP como o evento "a TV ligou"; uma janela de novas tentativas rápidas depois de um despertar; ler a energia primeiro; segurar as leituras de fundo enquanto teclas estão sendo enviadas; o que conta como recusa                                   | OCF para TVs: a própria documentação dele diz que "Most owners cannot acquire" a credencial por enquanto ([página de TVs](https://github.com/mbillow/localthings/blob/main/docs/samsung-tv.md)) |
| [Mrslimon/samstream](https://github.com/Mrslimon/samstream)                                                                       | Põe câmeras, mensagens e notificações na tela por um aplicativo Tizen próprio, instalado a partir do Home Assistant; além disso, o controle comum          | REST 8001, WebSocket do controle remoto 8002, o canal de configurações rápidas (só leitura), IP Control 1516 e 1515 (opcional), UPnP 9197, Wake-on-LAN, `sdb`; opcionalmente, o Home Assistant assume, para a TV, o lugar da nuvem do SmartThings | 69 estrelas; criado em 2026-11-04; 0.5.1b16, uma versão preliminar, em 2026-12-21; está no catálogo; anunciado no [fórum da comunidade](https://community.home-assistant.io/t/i-made-a-samsung-tv-integration-that-knock-off-smartthing-and-control-it-fully-local-puts-your-cameras-and-alerts-on-the-screen-with-reverse-engineered-local-control/1036593) | Apache-2.0                                            | Boa estrutura: biblioteca assíncrona própria em um workspace do uv, todas as regras do ruff, mypy, 12.000 linhas de testes; uma longa série de betas                                                                                            | Detectar outras entradas de configuração da mesma TV; uma captura de energia guiada e só de leitura para relatos de bug; como ele interpreta as configurações rápidas; a organização da documentação                                                              | Modo Desenvolvedor, um aplicativo na TV, uma conta Samsung; tirar a TV do aplicativo SmartThings                                                                                                |
| [anjulahettige/home-assistant-samsung-tv-ip-control](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control)       | Só IP Control: reprodutor de mídia e controle remoto; também um cartão, entrada de texto e uma ponte para o Harmony                                        | IP Control 1516; REST 8001 para o status dos aplicativos; WebSocket do controle remoto 8002 para texto; Wake-on-LAN como reserva                                                                                                                  | 7 estrelas; criado em 2026-08-16; 1.3.1 em 2026-12-13; fora do catálogo; testado em uma TV de 2025 e, por relato, em uma de 2024                                                                                                                                                                                                                             | MIT                                                   | A base de código pequena mais cuidadosa que encontramos: sem requirements, 3.300 linhas de testes para 2.900 de código, CodeQL, documentos que separam "a API aceitou" de "visto na TV"; mas um cliente síncrono em um executor, e só em inglês | **Fixar o certificado da TV**; publicar o resultado de um comando sem reiniciar o temporizador da sondagem; o que o `powerOn` faz de verdade; o aplicativo em execução sem um segundo emparelhamento; um teste que varre o repositório em busca de dados privados | O cliente síncrono, uma lista fixa de aplicativos, o cartão, a ponte, um endpoint HTTP                                                                                                          |
| [molhamalnasr/samsung-tizen-local](https://github.com/molhamalnasr/samsung-tizen-local)                                           | IP Control, controle remoto, configurações rápidas, arte, transmissão (casting), um agente instalado na TV, controle de soundbar, um cartão                | IP Control 1515 e 1516, WebSocket do controle remoto 8002, configurações rápidas, UPnP 9197, Wake-on-LAN, um agente próprio na TV                                                                                                                 | 6 estrelas; criado em 2026-12-07; 0.6.1; está no catálogo; testado em aparelhos de 2019, 2022 e 2026                                                                                                                                                                                                                                                         | MIT                                                   | Um adaptador por protocolo e bons documentos de protocolo e de limitações; um coordenador de 2.600 linhas; duas semanas de vida                                                                                                                 | Um [documento de limitações](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/LIMITATIONS.md) com limites de firmware medidos; verificar um canal uma única vez e não criar entidades quando ele não existe                                     | O agente na TV e o Modo Desenvolvedor, o escopo de soundbar, o cartão                                                                                                                           |
| [ZainAjam/SamsungSmartTVLocal](https://github.com/ZainAjam/SamsungSmartTVLocal)                                                   | Uma integração pequena que escolhe, na configuração, entre IP Remote e WebSocket com UPnP                                                                  | IP Control 1516 e 1515; WebSocket do controle remoto 8002; UPnP 9197                                                                                                                                                                              | Nenhuma estrela; criado em 2026-12-16; testado em uma QN90D de 2024 e em uma NU7100 de 2018                                                                                                                                                                                                                                                                  | Nenhuma                                               | Pequeno; o README diz exatamente quais controles foram conferidos na tela                                                                                                                                                                       | Em modo de espera, só o estado de energia é lido; as entidades aparecem depois que a TV informa o valor                                                                                                                                                           | Uma entidade `event` que repete mudanças de estado; uma lista fixa de aplicativos                                                                                                               |
| [iloveicedgreentea/py-samsungtv](https://github.com/iloveicedgreentea/py-samsungtv) (`pysamsungtv`)                               | Uma biblioteca assíncrona de IP Control                                                                                                                    | IP Control 1516 e 1515                                                                                                                                                                                                                            | 2 estrelas; último push em 2025-11-21                                                                                                                                                                                                                                                                                                                        | Nenhuma                                               | Tipada, pequena                                                                                                                                                                                                                                 | Testes ao vivo ativados por variáveis de ambiente, com o token guardado fora do repositório                                                                                                                                                                       | A afirmação de que os modelos de 2024 em diante fecharam as portas 8001 e 8002: outros projetos usam as duas em aparelhos de 2024 e 2025, então depende do modelo                               |
| [NickWaterton/samsung-tv-ws-api](https://github.com/NickWaterton/samsung-tv-ws-api) (`samsungframetv`)                            | Um fork do `samsungtvws` para a arte da Frame, com um cliente de IP Control e uma derivação própria do estado de energia                                   | Os mesmos do `samsungtvws`, mais o IP Control                                                                                                                                                                                                     | 206 estrelas; último push em 2026-12-10                                                                                                                                                                                                                                                                                                                      | LGPL-3.0                                              | Documentos minuciosos: uma matriz de suporte, uma [página sobre o estado de energia](https://github.com/NickWaterton/samsung-tv-ws-api/blob/master/docs/power-state.md), os códigos de erro da arte                                             | Combinar os sinais de energia e dizer qual resposta é só um palpite; confirmar com uma segunda leitura uma mudança que ninguém pediu; uma resposta lenta é ausência de informação, não "desligado"                                                                | A arte; a dependência                                                                                                                                                                           |
| [andrewgbooth/ha-samsung-frame](https://github.com/andrewgbooth/ha-samsung-frame)                                                 | Um reprodutor de mídia para a The Frame, com o IP Control como primeiro caminho                                                                            | IP Control, WebSocket do controle remoto, Wake-on-LAN                                                                                                                                                                                             | 2 estrelas; 0.4.1; último push em 2026-12-20                                                                                                                                                                                                                                                                                                                 | MIT                                                   | Cerca de 2.100 linhas; o controlador é uma máquina de estados simples, testada contra uma TV falsa                                                                                                                                              | Uma escolha mostrada na hora, marcada como não confirmada, depois confirmada ou corrigida; um comando novo cancela um que não terminou; `unknown` depois de um reinício, até a TV ser lida                                                                        | O escopo de Frame; a dependência do `samsungtvws`                                                                                                                                               |
| [bonzanni/ha-samsung-tv-frame](https://github.com/bonzanni/ha-samsung-tv-frame)                                                   | Os três estados da The Frame: desligada, assistindo, Modo Arte                                                                                             | REST, WebSockets do controle remoto e da arte, UPnP, Wake-on-LAN                                                                                                                                                                                  | 4 estrelas; 0.11.1; último push em 2026-11-05                                                                                                                                                                                                                                                                                                                | MIT                                                   | 5.600 linhas, com 15.000 linhas de testes; declara `quality_scale: silver`                                                                                                                                                                      | As [regras para contribuidores](https://github.com/bonzanni/ha-samsung-tv-frame/blob/main/AGENTS.md): medir em uma TV real antes de fixar um contrato, e como testar uma configuração com segurança                                                               | O escopo de Frame; a dependência                                                                                                                                                                |
| [danalec/ha-samsungtv](https://github.com/danalec/ha-samsungtv)                                                                   | Uma cópia da integração do core, com o acréscimo de sequências de teclas, entradas diretas e Wake-on-LAN                                                   | Os mesmos do core                                                                                                                                                                                                                                 | 3 estrelas; último push em 2026-12-03                                                                                                                                                                                                                                                                                                                        | Apache-2.0                                            | O código do core mais acréscimos, mantido em sincronia por um script                                                                                                                                                                            | Duas lições para o canal do controle remoto no M2 (veja a 6.2)                                                                                                                                                                                                    | Copiar o core                                                                                                                                                                                   |

Menores, parados ou fora do escopo:

- [jaruba/ha-samsungtv-tizen](https://github.com/jaruba/ha-samsungtv-tizen) (326
  estrelas, último push em 2022, ainda no catálogo) e
  `roberodin/ha-samsungtv-custom` são os antepassados da integração do ollo69.
  [sermayoral/ha-samsungtv-encrypted](https://github.com/sermayoral/ha-samsungtv-encrypted)
  cobre os aparelhos de 2014 e 2015. `Ape/samsungctl` (arquivado) falava o
  protocolo anterior a 2016. Nada a aproveitar: foram superados ou são mais
  antigos que o nosso escopo.
- [kjanko/samsung-homeassistant-soundbar](https://github.com/kjanko/samsung-homeassistant-soundbar)
  (MIT): as soundbars da Samsung respondem ao mesmo JSON-RPC na porta 1516. Uma
  ideia: um modo de som que o aparelho recusa sai da lista.
- [magnetgrouplabs/QuietThings](https://github.com/magnetgrouplabs/QuietThings)
  (MIT, no catálogo) é para TVs que rodam um launcher substituto, e
  `LarsNorgaard/samsung-tv-notify` (sem licença) precisa de um aplicativo
  próprio na TV. Os dois estão fora do nosso escopo.
- [JackJPowell/uc-intg-samsungtv](https://github.com/JackJPowell/uc-intg-samsungtv)
  (MPL-2.0) é um driver para o controle remoto da Unfolded Circle, feito sobre o
  `samsungtvws`. O README dele confirma que o SmartThings agora exige um plano
  pago.
- **UPnP/DMR e DIAL sozinhos.** As buscas não encontraram nenhum projeto para
  Samsung feito só com eles. A integração genérica
  [`dlna_dmr`](https://www.home-assistant.io/integrations/dlna_dmr/) do core do
  Home Assistant configura qualquer renderizador DLNA como reprodutor de mídia,
  com o estado enviado por eventos UPnP; a página dela avisa que "some devices,
  such as Samsung TVs, are rather picky about the source used to play from". A
  `samsungtv` do core usa o mesmo serviço de renderização para o volume. Nenhum
  dos dois consegue ligar uma TV, e as notas do fork sobre um modelo registram a
  porta 9197 fechada em modo de espera. O DIAL só abre os aplicativos que se
  registram nele; o fork o usa para transmitir o YouTube. Os dois ficam onde o
  inventário os coloca (linhas C18 e C19).
- Outros ecossistemas falam os mesmos protocolos das portas 8001 e 8002 e não
  acrescentam nada de novo: o
  [binding do openHAB](https://www.openhab.org/addons/bindings/samsungtv), um
  driver para o Hubitat, `mmende/homebridge-samsungtv-control2`.
- O core do Home Assistant tem mais duas integrações Samsung que usam hardware
  em vez da rede:
  [`samsung_exlink`](https://www.home-assistant.io/integrations/samsung_exlink/)
  (a porta RS-232 "ExLink"; a página dela diz que um conector ExLink de 3,5 mm é
  "found on higher-end sets (Q70 and above)", e que uma TV em modo de espera
  "only accepts the power-on command") e
  [`samsung_infrared`](https://www.home-assistant.io/integrations/samsung_infrared/).
  São a alternativa de reserva se a rede nunca conseguir despertar uma TV
  ([risco R1](#19-riscos)).

### 6.2 As ideias e onde elas entram neste plano

**LocalThings**
([página de TVs](https://github.com/mbillow/localthings/blob/main/docs/samsung-tv.md)).
O transporte dele não serve para a TV do Rodrigo, mas a página de TVs é a melhor
descrição que encontramos de como uma TV Samsung se comporta em torno do modo de
espera.

- O anúncio SSDP "alive" da própria TV é usado como o evento "ela ligou": ele
  dispara uma leitura imediata, em vez de esperar a próxima sondagem. Adotamos
  isso junto com a descoberta, no M5 ([seção 11.5](#115-descoberta-m5)).
- Depois de um despertar, ele tenta de novo com um timeout curto a cada 2
  segundos, durante 30 segundos, em vez de usar um único timeout longo. Nossa
  sequência de ligar sonda a cada segundo pelo mesmo motivo
  ([seção 10.6](#106-ligar-e-desligar)).
- Uma sondagem que encontra a TV de volta lê primeiro o estado de energia e já
  mostra "ligada"; a leitura completa vem em seguida. A nossa faz o mesmo.
- Por 6 segundos depois de uma tecla pressionada, as leituras de fundo dele são
  suspensas, para que uma rajada de teclas não fique na fila atrás das leituras.
  Adotamos uma pausa assim, com um limite para que a sondagem nunca possa ser
  adiada para sempre ([seção 10.4](#104-dados-de-runtime-e-coordenadores)).
- Uma resposta de sucesso que traz `result: false` é uma recusa. Uma recusa só é
  aceita como "nada a fazer" depois que uma nova leitura mostra que o valor já
  está definido.
- A saída de som é um sensor só de leitura nas TVs que confirmam a escrita e não
  trocam. Rótulos e identificadores vêm da TV, não de uma lista de modelos. Um
  valor que a TV informa e nunca anuncia é lembrado e oferecido.
- Quando encontra uma capacidade que não sabe mapear, ele cria um problema de
  reparo que pede o download dos diagnósticos. Adotamos isso no M5
  ([seção 14.2](#142-reparos-m5)).

**SamStream**
([configuração](https://github.com/Mrslimon/samstream/blob/main/docs/setup.md),
[referência](https://github.com/Mrslimon/samstream/blob/main/docs/reference.md),
[solução de problemas](https://github.com/Mrslimon/samstream/blob/main/docs/troubleshooting.md)).

- Ele procura outras entradas de configuração que apontam para a mesma TV (por
  endereço, MAC ou identificador do dispositivo, nos domínios das integrações
  que conhece), lista essas entradas nos diagnósticos e só cria um reparo onde
  elas realmente brigam. O README dele chama a integração nativa de "the usual
  cause of repeated 'Allow?' popups". Adotamos a lista nos diagnósticos a partir
  do M1 e o reparo no M5.
- Uma captura guiada para relatos de bug de energia: o usuário desliga e liga a
  TV quando solicitado, e a ferramenta registra, uma vez por segundo e só lendo,
  a página REST, quais portas respondem e a tabela ARP. Nosso script de captura
  ganha o mesmo modo no M0; é assim que o item V1 é executado.
- Do canal de configurações rápidas, ele tira os valores das partes não
  traduzidas de um item (o identificador, o nome do ícone) e nunca do rótulo;
  blocos com conteúdo privado (o nome do Wi-Fi, os dispositivos Bluetooth
  emparelhados) nunca são repassados. É a segunda descrição independente desse
  canal, e ele só o lê sob demanda, nunca por sondagem.
- O `createAccessToken` mostra um pop-up a cada chamada, por isso só é chamado
  quando o usuário pediu para emparelhar.
- O controle deslizante de volume fica oculto enquanto o som sai pela saída
  óptica ou por ARC, porque nesse caso a TV informa volume 0.
- Cada integração mostra o próprio nome no pop-up da TV. Nosso README diz qual
  nome a nossa mostra, para que um pop-up com outro nome possa ser atribuído a
  outra integração.

**Samsung TV IP Control, de anjulahettige**
([arquitetura](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/ARCHITECTURE.md),
[solução de problemas](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/TROUBLESHOOTING.md),
[compatibilidade](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/COMPATIBILITY.md)).
O projeto mais próximo do nosso M1 e a fonte das duas descobertas que mais mudam
este plano.

- **Fixação do certificado, com confiança no primeiro uso.** Ele conecta sem
  token, registra o SHA-256 do certificado da TV e só então emparelha. Toda
  requisição posterior confere o certificado antes de enviar o token; um
  certificado diferente interrompe a requisição. Adotamos isso a partir do M1
  ([seção 10.3](#103-clientes-de-protocolo)).
- **Publicação do resultado de um comando.** O resultado esperado de um comando
  é mostrado na hora, sem uma requisição extra. Nenhuma atualização é forçada
  depois de um comando, porque todas as requisições à TV são serializadas e a
  próxima tecla ficaria esperando atrás da sondagem. E o resultado não é
  publicado por `async_set_updated_data`, porque isso reinicia o temporizador da
  sondagem: com teclas repetidas, a sondagem de reconciliação nunca rodava.
  Nosso coordenador segue as três regras
  ([seção 10.4](#104-dados-de-runtime-e-coordenadores)).
- **O que o `powerOn` faz de verdade.** Um aparelho em modo de espera muitas
  vezes responde ao `powerOn` com -32002, ou derruba a conexão, e liga mesmo
  assim. Depois do `powerOn`, a TV pode informar modo de espera por mais alguns
  segundos. Em alguns aparelhos, o `powerOn` abre o Samsung Home, enquanto a
  tecla de energia retoma a última entrada ou o último aplicativo.
  ([seção 10.6](#106-ligar-e-desligar), itens V18 e V19).
- **O aplicativo em execução sem o segundo emparelhamento.** O REST na porta
  8001 responde o status de um aplicativo com um indicador `visible` e não
  precisa de emparelhamento. Uma TV que tem o cliente definido como "Deny", ou
  que está em outra VLAN, responde 401.
- **Robustez no tratamento das respostas.** O `id` JSON-RPC da resposta precisa
  bater com o da requisição (a TV dele devolve os ids como strings); o corpo é
  limitado a 64 KiB; texto que veio do aparelho nunca é copiado para uma
  exceção.
- **Um teste de publicação.** Um teste varre o repositório inteiro em busca de
  endereços privados, endereços MAC, endereços de e-mail, caminhos da pasta
  pessoal e padrões de segredos. Adotamos isso no M0
  ([seção 15.4](#154-o-que-é-testado)).
- **Tipos de evidência.** A tabela de compatibilidade dele separa "a API aceitou
  o comando" de "o estado lido de volta mudou" e de "visto na tela". Nossas
  notas de protocolo e o checklist manual usam os mesmos três termos.
- A reconfiguração emparelha de novo por conta própria quando o token é
  rejeitado, porque o Home Assistant não inicia uma reautenticação enquanto um
  fluxo de reconfiguração está aberto.

**samsung-tizen-local**
([limitações](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/LIMITATIONS.md),
[protocolo](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/PROTOCOL.md)).

- Um documento de limitações: uma linha datada por limite medido em um firmware.
  Mantemos o mesmo registro em `docs/limitations.md` a partir do M1.
- As portas 1515 e 1516 exigem tanto `Accept: application/json` quanto
  `Content-Type: application/json`; sem eles, a TV responde HTTP 400.
- O `soundModeControl` "only adjusts internal TV speakers" e "is disabled on
  `AudioOut/Optical`" (Q70R de 2019). Com áudio externo, a TV informa a saída
  como "External", trava o volume em 0 e recusa volume absoluto. Pode ser por
  isso que o modo de som está indisponível na Q70C hoje (item V20).
- O canal de configurações rápidas existe nos firmwares de 2022 a 2026 e não nos
  aparelhos de 2019. Ele verifica uma única vez e não cria entidades onde o
  canal não existe, o que também é a nossa regra de capacidades
  ([seção 10.8](#108-capacidades)).
- Uma configuração da TV para citar no nosso README: a "Access Notification" do
  gerenciador de conexão de dispositivos definida como "First Time Only".

**O `samsungtvws` e a pull request 236.** O autor diz que o code owner do core
concordou em levar o IP Control para a `samsungtv` do core e mantém um branch do
Home Assistant para isso; nenhuma pull request chegou ao core até agora
(conferido em 2026-12-22). Veja o [risco R15](#19-riscos). A discussão também
traz a explicação mais clara de por que o Wake-on-LAN falha na TV do Rodrigo:
"When activating 'IP Remote on the TV', the network adapter of the TV does not
go to sleep anymore and port 1516 is always reachable. It does mean that the
Wake On LAN packets don't turn on the TV anymore".

**O fork de NickWaterton**
([página sobre o estado de energia](https://github.com/NickWaterton/samsung-tv-ws-api/blob/master/docs/power-state.md)).
Nenhum sinal isolado acerta em todos os modelos, por isso ele combina o IP
Control, o REST e o canal de arte, e devolve, com cada resposta, se ela foi
medida ou estimada. Ele só informa um estado novo depois que duas leituras
seguidas concordam, a não ser que o estado bata com um evento que provocou a
verificação, e descarta uma verificação que levou mais de 10 segundos, em vez de
lê-la como "desligado". Adotamos a segunda leitura para as mudanças que não
provocamos ([seção 10.5](#105-estado-de-energia)).

**As duas integrações para a Frame.** Da de andrewgbooth: depois de um reinício,
o estado é `unknown` até a TV ser lida, nunca um "desligado" presumido; um
comando novo cancela a confirmação de um que não terminou. Das
[regras para contribuidores](https://github.com/bonzanni/ha-samsung-tv-frame/blob/main/AGENTS.md)
de bonzanni: medir o comportamento exato em uma TV real antes de fixar um
contrato no código; tratar documentação, outros projetos e outros modelos como
hipóteses; para testar uma configuração, registrar o valor original, fazer a
menor mudança reversível, ler de volta, restaurar e verificar. Essas regras
entram no nosso `AGENTS.md` ([seção 16.1](#161-estrutura)). Um dos registros
datados de experimentos dele também descobriu que a rede do WSL2 não repassa
broadcasts limitados: um teste de Wake-on-LAN feito de uma máquina de
desenvolvimento com WSL2 não prova nada.

**A cópia do core feita por danalec.** Duas lições para o M2. Uma TV que rejeita
o token do controle remoto responde a um comando com uma mensagem de não
autorizado e mantém o socket aberto, então a rejeição precisa ser percebida
durante a operação normal, e não só na hora de conectar. E uma exceção dentro do
laço de recepção não pode derrubar a conexão enquanto o resto da integração
ainda acredita que ela está viva.

### 6.3 Fatos que mais de um projeto relata

Estas são as observações que têm peso porque projetos independentes, em TVs
diferentes, relatam a mesma coisa. "Briefing" é o que foi medido na TV do
Rodrigo em 2026-12-22.

| Fato                                                                                                                        | Relatado por                                                                                                                                                                                                                                                                                                                                                                       | Onde entra                                                                                                                                        |
| --------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Um novo emparelhamento invalida o token de IP Control anterior**                                                          | Pull request 236 (S95C de 2023): "The TV keeps a single access token; pairing again invalidates the previous one"; anjulahettige (uma QN85D de 2024, por relato); samsung-tizen-local (Q70R de 2019); SamsungSmartTVLocal (QN90D de 2024). Em sentido contrário: as notas do fork listam um erro -32011, "All AccessToken occupied", que sugere mais de uma vaga em algum firmware | Item V17; [seção 10.7](#107-emparelhamento-e-tokens); [seção 18.7](#187-migração-a-partir-do-fork); [Q17](#20-perguntas-em-aberto-para-o-rodrigo) |
| A porta 1516 continua aberta em modo de espera e o `powerOn` desperta a TV                                                  | Briefing (Q70C de 2023); pull request 236 (S95C de 2023); anjulahettige (um aparelho de 2025, em cerca de meio segundo); as notas do fork (Frame de 2026: 1516, 8001 e 8002 abertas em todos os estados); NickWaterton (Frame de 2022)                                                                                                                                             | A base do M1                                                                                                                                      |
| Mas não em todos os modelos                                                                                                 | NickWaterton (a Frame de 2021 recusa o IP Control em modo de espera, e por até um minuto depois de despertar); o worksheet da Samsung ("After approximately 1 minute the TV will go offline")                                                                                                                                                                                      | [Risco R1](#19-riscos), item V1                                                                                                                   |
| Com o IP Remote habilitado, o Wake-on-LAN deixa de ligar a TV                                                               | Pull request 236; anjulahettige (nunca o viu despertar o aparelho testado); briefing                                                                                                                                                                                                                                                                                               | Explica a [seção 8.1](#81-fatos-do-briefing-comprovados-em-2026-12-22); o Wake-on-LAN continua em "depois"                                        |
| Um token obsoleto é respondido com um -32700 "Parse error" puro, fora do envelope JSON-RPC                                  | Pull request 236; o fork; samsung-tizen-local                                                                                                                                                                                                                                                                                                                                      | [Seção 9.3](#93-ip-control-porta-1516)                                                                                                            |
| Aparelhos de 2019 e anteriores: porta 1515, e TLS com uma chave Diffie-Hellman que o OpenSSL atual recusa                   | O worksheet da Samsung (a porta); a revisão da pull request; samsung-tizen-local                                                                                                                                                                                                                                                                                                   | Linha A13, depois                                                                                                                                 |
| Em modo de espera, só o estado de energia é confiável                                                                       | A revisão da pull request (o mudo e o alto-falante são lidos de forma diferente em modo de espera); SamsungSmartTVLocal; anjulahettige (um ajuste de volume em modo de espera recebe "ok" e não é aplicado)                                                                                                                                                                        | [Seção 10.4](#104-dados-de-runtime-e-coordenadores); [seção 13.2](#132-erros)                                                                     |
| O `getTVStates` continua informando a entrada HDMI que está por baixo enquanto o Samsung Home ou um aplicativo está na tela | anjulahettige; o SamStream vê o inverso pelo REST ("Live TV and HDMI look like the last app")                                                                                                                                                                                                                                                                                      | [Seção 12.4](#124-o-reprodutor-de-mídia)                                                                                                          |
| O canal de configurações rápidas existe e não precisa de emparelhamento                                                     | O fork (vários modelos); SamStream (QN800C de 2023); samsung-tizen-local (só firmwares de 2022 a 2026)                                                                                                                                                                                                                                                                             | O M4 agora se apoia em três descrições                                                                                                            |
| O status de aplicativos por REST, o UPnP e o canal do controle remoto recusam clientes de outra sub-rede                    | A documentação do core; SamStream; anjulahettige; samsung-tizen-local                                                                                                                                                                                                                                                                                                              | Um pré-requisito no README                                                                                                                        |

### 6.4 O que o levantamento mudou neste plano

1. **O emparelhamento é tratado como exclusivo até prova em contrário.** O plano
   não supõe mais que um segundo controlador possa emparelhar ao lado da
   integração em uso. O script de captura e a nossa integração podem reutilizar
   um token existente, todo emparelhamento novo é supervisionado, e a migração
   diz o que acontece com a integração em uso
   ([seção 10.7](#107-emparelhamento-e-tokens),
   [seção 18.7](#187-migração-a-partir-do-fork), item V17,
   [Q17](#20-perguntas-em-aberto-para-o-rodrigo)).
2. **O certificado da TV é fixado a partir do M1**, em vez de ser aceito sem
   conferência, com um fluxo para o caso de um certificado que mudou
   ([seção 10.3](#103-clientes-de-protocolo),
   [seção 11.4](#114-reautenticação-m1), item V21).
3. **O coordenador publica resultados de comandos e pushes sem reiniciar o
   temporizador da sondagem,** não força nenhuma atualização completa depois de
   um comando e segura as leituras de fundo durante uma rajada de teclas
   ([seção 10.4](#104-dados-de-runtime-e-coordenadores)).
4. **Energia:** uma mudança que não provocamos é confirmada por uma segunda
   leitura; um `powerOn` respondido com -32002 ou cortado não é uma falha; a
   confirmação de que a TV ligou é a leitura pelo IP Control, porque o REST pode
   levar mais de 15 segundos para voltar a responder depois de um despertar; uma
   fonte escolhida enquanto a TV liga é enviada até a TV informá-la
   ([seção 10.5](#105-estado-de-energia), [seção 10.6](#106-ligar-e-desligar)).
5. **Em modo de espera, só a energia é lida, e os comandos que precisam da TV
   ligada são recusados com "a TV está desligada"**, em vez de serem enviados e
   dados como feitos ([seção 13.2](#132-erros)).
6. **Novas linhas no inventário** para o que outros projetos têm e o fork não
   tem ([seção 7.9](#79-o-que-o-levantamento-acrescenta)).
7. **Os diagnósticos listam outras integrações configuradas para a mesma TV,** e
   um problema de reparo explica uma disputa pelo emparelhamento
   ([seção 14](#14-diagnósticos-e-reparos)).
8. **Testes e processo:** um teste de publicação, três tipos de evidência, uma
   regra de medir antes de fixar um contrato, o jeito seguro de testar uma
   configuração e testes ao vivo que ficam desligados a menos que sejam pedidos
   ([seção 15](#15-estratégia-de-testes), [seção 16.1](#161-estrutura)).
9. **Seis itens novos para a Q70C** (V17 a V22) e três alterados (V1, V3 e V12)
   ([seção 15.5](#155-lista-de-verificações-ao-vivo-na-q70c)).
10. **Dois riscos novos e duas perguntas novas:** o core pode ganhar o IP
    Control (R15, Q18), e um falso "ligado" durante o modo de espera dispararia
    automações (R16); reutilizar o token existente é a Q17
    ([seção 19](#19-riscos),
    [seção 20](#20-perguntas-em-aberto-para-o-rodrigo)).

### 6.5 O que deixamos de fora de propósito

- **Qualquer coisa instalada na TV, o Modo Desenvolvedor, uma conta Samsung.**
  Vários projetos seguem esse caminho para desenhar na tela. É outro produto,
  com uma superfície de ataque maior, e já é um não objetivo
  ([seção 3.2](#32-não-objetivos)).
- **Virar o endpoint SmartThings da TV, ou falar OCF.** Isso dá estado por push,
  e tira a TV do aplicativo SmartThings ou exige uma credencial que a maioria
  dos donos não consegue obter.
- **O `samsungtvws` como dependência**, pelos motivos da
  [seção 10.3](#103-clientes-de-protocolo). Seis dos projetos levantados
  dependem dele; todo projeto que fala IP Control escreveu esse cliente por
  conta própria, porque a biblioteca ainda não tem um.
- **Um coordenador que faz tudo.** Dois projetos têm um de 2.600 e um de 5.500
  linhas. O nosso continua pequeno porque o protocolo de rede fica em `samsung/`
  e a lógica de energia em `power.py`.
- **Listas embutidas no código**: listas de aplicativos permitidos, tabelas de
  modelos, listas de teclas permitidas. O que uma TV tem é o que ela respondeu.
- **Cartões de front-end, pontes para outros controles remotos, endpoints
  HTTP.**

## 7. Inventário de recursos do fork: manter, depois, descartar

A regra por trás de cada linha: primeiro o controle só local, primeiro a Q70C do
Rodrigo, e nenhum recurso sem teste.

- **Manter** quer dizer que está nos marcos M1 a M5, normalmente redesenhado. O
  marco é indicado.
- **Depois** quer dizer que é um recurso razoável de que nada precisa ainda. Não
  está agendado.
- **Descartar** quer dizer que não pretendemos construí-lo.

As seções 7.1 a 7.8 percorrem o fork. A seção 7.9 acrescenta o que o
levantamento das outras integrações trouxe
([seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma)).

### 7.1 Configuração e conexão

| #   | Recurso do fork                                                                                                                | Decisão         | Por quê, e o que fazemos no lugar                                                                                                                                |
| --- | ------------------------------------------------------------------------------------------------------------------------------ | --------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| A1  | Configuração digitando o endereço da TV e um nome                                                                              | Manter (M1)     | O único caminho obrigatório.                                                                                                                                     |
| A2  | O primeiro passo escolhe entre "Local only", OAuth2 do SmartThings ou um vínculo com a entrada SmartThings do core             | Descartar       | O produto é só local; não há o que escolher.                                                                                                                     |
| A3  | Emparelhamento do WebSocket do controle remoto na configuração (pop-up na tela, token, 8002 de preferência, 8001 como reserva) | Manter (M2)     | Vira um segundo emparelhamento, opcional. O M1 não precisa dele.                                                                                                 |
| A4  | Emparelhamento do IP Control, escondido em Reconfigurar (portas 1516 e depois 1515, pop-up de 30 s)                            | Manter (M1)     | Promovido a passo principal da configuração: é a camada que liga a TV. O passo também aceita um token já existente ([seção 10.7](#107-emparelhamento-e-tokens)). |
| A5  | ID único a partir do ID do dispositivo no REST, com o MAC como reserva e, depois, o host                                       | Manter (M1)     | Só o UUID do dispositivo. Uma identidade baseada no host nunca é guardada; se o UUID não puder ser lido, a configuração falha e é tentada de novo.               |
| A6  | Menu de reconfiguração: conexão, autenticação, dispositivo SmartThings, IP Control                                             | Manter (M1, M2) | Reduzido a: mudar o endereço, emparelhar de novo.                                                                                                                |
| A7  | Reautenticação, só para o OAuth do SmartThings                                                                                 | Manter (M1)     | O mesmo mecanismo, para os tokens locais: um token de IP Control ou do controle remoto rejeitado abre um fluxo de reautenticação.                                |
| A8  | Nenhuma descoberta                                                                                                             | Manter (M5)     | Novidade nossa: descoberta por SSDP, zeroconf e DHCP, e atualização do endereço pela descoberta.                                                                 |
| A9  | Importação por YAML de listas antigas de fontes, aplicativos e canais                                                          | Descartar       | Sem YAML.                                                                                                                                                        |
| A10 | Uma entrada por TV, várias TVs                                                                                                 | Manter (M1)     | `integration_type: device`.                                                                                                                                      |
| A11 | Opção para o nome que a TV mostra para o Home Assistant na lista de dispositivos dela                                          | Descartar       | Um nome de cliente fixo. O token do controle remoto fica preso a ele, então ele nunca pode mudar por acidente.                                                   |
| A12 | Uma porta comprovada por canal (REST na 8001 enquanto o WebSocket com token fica na 8002; reserva automática)                  | Manter (M2)     | Canal do controle remoto: 8002, depois 8001, com a escolha lembrada. O REST fica na 8001 até que um modelo exija outra coisa.                                    |
| A13 | TLS legado para aparelhos anteriores a 2020 (porta 1515, Diffie-Hellman fraco)                                                 | Depois          | Desnecessário para modelos de 2020 em diante. O Home Assistant já tem uma lista de cifras para isso (`SSLCipherList.INSECURE`).                                  |
| A14 | Verificação da versão mínima do Home Assistant, com uma notificação                                                            | Descartar       | O `hacs.json` traz a versão mínima.                                                                                                                              |
| A15 | Uma "reload fingerprint" e um nonce de geração para evitar laços de recarga quando fatos aprendidos são salvos                 | Descartar       | Nenhum update listener. Os fatos aprendidos vão para um `Store`; as opções usam `OptionsFlowWithReload`. Veja a [seção 10.9](#109-onde-fica-cada-tipo-de-dado).  |

### 7.2 Energia

| #   | Recurso do fork                                                                                                                   | Decisão     | Por quê, e o que fazemos no lugar                                                                                                                                                                                                                                                                                                                                              |
| --- | --------------------------------------------------------------------------------------------------------------------------------- | ----------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| B1  | Estado de energia pelo `PowerState` do REST                                                                                       | Manter (M1) | Sinal principal na Q70C: sem emparelhamento, sem efeito colateral, responde em modo de espera.                                                                                                                                                                                                                                                                                 |
| B2  | Estado de energia pela leitura do `powerControl` do IP Control                                                                    | Manter (M1) | Conferência cruzada depois de um comando de energia, e a reserva quando o REST não tem `PowerState`.                                                                                                                                                                                                                                                                           |
| B3  | Estado de energia pelo WebSocket que permanece conectado, mais uma thread de ping ICMP ou TCP a cada segundo                      | Descartar   | Abrir um WebSocket pode despertar algumas TVs (comentário do próprio core), e um ping não prova nada sobre o painel.                                                                                                                                                                                                                                                           |
| B4  | Opção: um sensor binário externo decide o estado de energia                                                                       | Descartar   | Uma entidade de template faz isso fora da integração.                                                                                                                                                                                                                                                                                                                          |
| B5  | Opção: leitura do mudo por UPnP para detectar um "falso ligado"                                                                   | Descartar   | Um contorno para aparelhos antigos sem `PowerState`.                                                                                                                                                                                                                                                                                                                           |
| B6  | Ligar pelo `powerOn` do IP Control                                                                                                | Manter (M1) | O motivo de esta integração existir.                                                                                                                                                                                                                                                                                                                                           |
| B7  | Ligar por Wake-on-LAN (padrão), com opções de número de repetições e de broadcast                                                 | Depois      | Não funciona na Q70C, e o levantamento diz por quê: com o IP Remote habilitado, o adaptador de rede da TV fica acordado, então um pacote mágico não tem o que despertar. Vale a pena ter para modelos sem IP Control; a própria Samsung recomenda enviar os dois ([worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)). |
| B8  | Ligar pelo SmartThings                                                                                                            | Descartar   | Nuvem.                                                                                                                                                                                                                                                                                                                                                                         |
| B9  | `KEY_POWER` pelo WebSocket antes do método de despertar configurado                                                               | Descartar   | `KEY_POWER` é uma tecla de alternância. Nunca é enviada para ligar uma TV.                                                                                                                                                                                                                                                                                                     |
| B10 | "Wake nudge": repetir um despertar idempotente em +3 s e +10 s enquanto a TV responde mas informa modo de espera                  | Manter (M1) | Parte da sequência de ligar.                                                                                                                                                                                                                                                                                                                                                   |
| B11 | Proteção contra repetição ao ligar: nenhum segundo comando de energia enquanto a TV está ligando                                  | Manter (M1) | Idem.                                                                                                                                                                                                                                                                                                                                                                          |
| B12 | Uma fonte selecionada enquanto a TV liga é aplicada assim que a TV está de pé                                                     | Manter (M1) | Idem.                                                                                                                                                                                                                                                                                                                                                                          |
| B13 | Desligar pelo IP Control com três resultados possíveis (desligada, ainda ligada, desconhecido)                                    | Manter (M1) | "Desconhecido" conta como desligada. Nenhuma tecla de alternância é enviada na dúvida.                                                                                                                                                                                                                                                                                         |
| B14 | Desligar pela `KEY_POWER` (mantida pressionada por 3 s nas Frames)                                                                | Depois      | Só para TVs sem IP Control.                                                                                                                                                                                                                                                                                                                                                    |
| B15 | Estado forçado para desligado por 20 s depois de desligar; retenções otimistas                                                    | Manter (M1) | Como um estado transitório com limite, dentro do coordenador.                                                                                                                                                                                                                                                                                                                  |
| B16 | Uma entidade `switch` de energia separada                                                                                         | Descartar   | O reprodutor de mídia é o controle de energia.                                                                                                                                                                                                                                                                                                                                 |
| B17 | "Sync turn on/off": ligar e desligar outras entidades junto com a TV                                                              | Descartar   | Para isso existem as automações.                                                                                                                                                                                                                                                                                                                                               |
| B18 | Botão de reiniciar (`reboot` do IP Control)                                                                                       | Manter (M3) | `button` com a classe de dispositivo `restart`.                                                                                                                                                                                                                                                                                                                                |
| B19 | Opções da Frame: alternar o Modo Arte nos comandos de energia, informar desligada no Modo Arte, fonte depois de sair do Modo Arte | Descartar   | Só para a Frame.                                                                                                                                                                                                                                                                                                                                                               |

### 7.3 Reprodutor de mídia

| #   | Recurso do fork                                                                                                                       | Decisão             | Por quê, e o que fazemos no lugar                                                                                                                                                                            |
| --- | ------------------------------------------------------------------------------------------------------------------------------------- | ------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| C1  | Volume e mudo lidos pelo IP Control, com UPnP como reserva                                                                            | Manter (M1)         | Só IP Control. O UPnP como reserva fica em "depois", para TVs sem IP Control.                                                                                                                                |
| C2  | Definir volume, passo de volume e mudo, levando em conta a saída de som (a TV recusa volume absoluto em algumas saídas externas)      | Manter (M1)         | Uma recusa é lembrada por saída; o `VOLUME_SET` fica oculto enquanto a saída atual o recusa, ou enquanto a TV informa uma saída externa com o volume travado em 0.                                           |
| C3  | Opção: espelhar o volume de outro reprodutor de mídia (um receiver) enquanto o som é externo                                          | Depois              | Só se a instalação do Rodrigo precisar.                                                                                                                                                                      |
| C4  | Lista de fontes como um dicionário JSON em texto livre, com os prefixos `KEY_`, `ST_` e `IP_`                                         | Descartar           | As fontes vêm da TV. Nada de dicionários digitados à mão.                                                                                                                                                    |
| C5  | Entradas lidas da TV com os nomes da própria TV, só as conectadas (canal de configurações rápidas)                                    | Manter (M4)         | O M1 começa com os nomes fixos do IP Control (TV, HDMI 1 a 4).                                                                                                                                               |
| C6  | Fonte atual: o aplicativo em execução; se não, a entrada do IP Control; se não, a entrada das configurações rápidas                   | Manter (M1, M2, M4) | Uma única regra de resolução, no coordenador.                                                                                                                                                                |
| C7  | Troca de entrada: primeiro as configurações rápidas, depois o IP Control, depois `KEY_HDMIn`                                          | Manter (M1, M4)     | IP Control no M1; configurações rápidas de preferência a partir do M4. Sem teclas HDMI numeradas (alguns modelos as ignoram).                                                                                |
| C8  | Lista de aplicativos pelo canal do controle remoto, pelos blocos da tela inicial ou por um dicionário manual; opção "app load method" | Manter (M2, M4)     | Aplicativos descobertos, guardados em cache em um `Store`; a opção é uma seleção múltipla tipada de quais aplicativos mostrar. Sem dicionário manual.                                                        |
| C9  | Detecção do aplicativo em execução varrendo todos os aplicativos pelo WebSocket, ou pelo status REST de cada aplicativo               | Manter (M2)         | Status REST, só para os aplicativos que o usuário selecionou, com limite de frequência. A leitura do status não precisa de emparelhamento (a verificar, V12), então não depende do canal do controle remoto. |
| C10 | Três métodos de abertura de aplicativos como opção do usuário, sufixos por aplicativo (`@run_app_rest`)                               | Manter (M2)         | Uma única estratégia automática: abrir, verificar pelo status REST, lembrar qual método funciona nesta TV. Sem opção.                                                                                        |
| C11 | Deep links (`extra.launch_data`)                                                                                                      | Depois              |                                                                                                                                                                                                              |
| C12 | Ícone do aplicativo como imagem da mídia, lido da TV                                                                                  | Manter (M4)         | Servido pelo proxy de imagens de mídia do Home Assistant; nada é gravado em `www`.                                                                                                                           |
| C13 | Busca de logotipos online, logotipos de aplicativos embutidos, pasta de logotipos personalizados, opção de estilo de logotipo         | Descartar           | Servidor externo, correspondência aproximada, imagens de terceiros.                                                                                                                                          |
| C14 | Lista de canais, mapa de nomes de canais, leitura do canal do sintonizador, "show channel number"                                     | Depois              | Depende de o Rodrigo usar ou não o sintonizador ([Q10](#20-perguntas-em-aberto-para-o-rodrigo)).                                                                                                             |
| C15 | `play_media` com `send_key` e sequências de teclas (`KEY_A+1500+KEY_B`)                                                               | Descartar           | Teclas são assunto do `remote.send_command`, que tem `delay_secs`, `hold_secs` e `num_repeats`.                                                                                                              |
| C16 | `play_media` para aplicativos                                                                                                         | Manter (M2)         | `media_content_type: app`.                                                                                                                                                                                   |
| C17 | `play_media` para canais                                                                                                              | Depois              | Junto com a C14.                                                                                                                                                                                             |
| C18 | `play_media` para URLs: reprodução DLNA, navegador, HLS                                                                               | Depois              | Uma URL no navegador pelo `directAccessControl` do IP Control é a primeira candidata.                                                                                                                        |
| C19 | Transmissão do YouTube pelo `casttube` (DIAL)                                                                                         | Descartar           | Uma dependência a mais por causa de um aplicativo.                                                                                                                                                           |
| C20 | Suporte a navegador de mídia e a fonte de mídia                                                                                       | Depois              | Aplicativos como uma árvore de navegação são uma continuação natural do M4.                                                                                                                                  |
| C21 | Reproduzir, pausar, parar, próximo e anterior como teclas do controle remoto, com um estado "reproduzindo" inventado                  | Manter (M2)         | As teclas, sem o estado inventado: a TV não informa a reprodução.                                                                                                                                            |
| C22 | Modo de som no reprodutor de mídia                                                                                                    | Manter (M3, M4)     | IP Control onde a TV o suporta; configurações rápidas no restante (o caso da Q70C).                                                                                                                          |
| C23 | Modo de imagem como atributo do reprodutor de mídia e um serviço `select_picture_mode`                                                | Descartar           | Uma entidade `select` (E1).                                                                                                                                                                                  |
| C24 | Atributos de estado extras (endereço, ID da entrada, resolução, lista de modos de imagem, status da arte)                             | Descartar           | Diagnósticos, não atributos.                                                                                                                                                                                 |
| C25 | `send_text` (digita em um campo de texto nativo do Tizen)                                                                             | Depois              | Uma ação pequena, quando o canal do controle remoto existir.                                                                                                                                                 |
| C26 | Iniciar e parar o Hue Sync                                                                                                            | Descartar           | Só SmartThings.                                                                                                                                                                                              |

### 7.4 Entidade de controle remoto

| #   | Recurso do fork                                                                                   | Decisão         | Por quê, e o que fazemos no lugar                                                                                                                       |
| --- | ------------------------------------------------------------------------------------------------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| D1  | Uma entidade `remote` que espelha o reprodutor de mídia e chama os serviços dele                  | Manter (M1)     | A mesma entidade, mas ela fala direto com os clientes de protocolo. Nenhuma entidade chama outra entidade.                                              |
| D2  | `send_command` com uma lista de teclas e `num_repeats`                                            | Manter (M1, M2) | Mais `delay_secs` e `hold_secs`. O M1 envia o conjunto de teclas do IP Control; o M2 acrescenta todos os códigos `KEY_*` pelo canal do controle remoto. |
| D3  | Uma minilinguagem em texto para atrasos e teclas mantidas (`KEY_HOME+1500+KEY_RIGHT`, `KEY,3000`) | Descartar       | No lugar, os argumentos padrão de `remote`.                                                                                                             |
| D4  | Teclas com prefixo (`ST_...`, `IP_...`)                                                           | Descartar       | O transporte é um detalhe de implementação.                                                                                                             |
| D5  | Mensagens de mouse, toque e gamepad                                                               | Descartar       |                                                                                                                                                         |

### 7.5 Entidades do IP Control

| #   | Recurso do fork                                                                                                                                             | Decisão     | Por quê, e o que fazemos no lugar                                                                                                                                                            |
| --- | ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| E1  | Seletor de modo de imagem (variantes HDR, modos de IA)                                                                                                      | Manter (M3) | As opções são chaves estáveis traduzidas pelo Home Assistant; a lista por entrada vem das configurações rápidas no M4.                                                                       |
| E2  | Número de luz de fundo (0 a 50)                                                                                                                             | Manter (M3) | Habilitado por padrão.                                                                                                                                                                       |
| E3  | Números de contraste, brilho, nitidez, cor e matiz                                                                                                          | Manter (M3) | Desabilitados por padrão.                                                                                                                                                                    |
| E4  | Seletor de tom de cor                                                                                                                                       | Manter (M3) | Desabilitado por padrão.                                                                                                                                                                     |
| E5  | Seletor de alto-falante, com a lista de dispositivos externos por nome                                                                                      | Manter (M3) | Primeiro, alto-falante da TV ou externo; dispositivos com nome, depois.                                                                                                                      |
| E6  | Seletores avançados: Auto Motion Plus, aplicar configurações de imagem, brilho de pico, otimizador de contraste, mapeamento de tons HDR                     | Manter (M3) | Desabilitados por padrão, e criados só quando esta TV já respondeu à leitura pelo menos uma vez. A expectativa é que o brilho de pico e o mapeamento de tons HDR continuem ausentes na Q70C. |
| E7  | Interruptores avançados: remasterização HDR automática, otimização de brilho, iluminação por movimento, economia de energia automática, economia de energia | Manter (M3) | A mesma regra. A expectativa é que a remasterização HDR automática continue ausente na Q70C.                                                                                                 |
| E8  | Número de gama BT.1886, balanço de branco                                                                                                                   | Descartar   | Ferramentas de calibração, não de automação.                                                                                                                                                 |
| E9  | Seletor de modo de som pelo IP Control                                                                                                                      | Manter (M3) | No reprodutor de mídia (`select_sound_mode`), não em uma entidade separada.                                                                                                                  |
| E10 | Seis sensores de diagnóstico que repetem o estado do IP Control (entrada, modo de imagem, modo de som, tamanho da imagem, mudo, volume)                     | Descartar   | O reprodutor de mídia e os seletores já mostram isso.                                                                                                                                        |
| E11 | Modo Arte e Modo Ambiente pelo IP Control                                                                                                                   | Descartar   | Frame.                                                                                                                                                                                       |
| E12 | Abrir uma URL no navegador da TV (`directAccessControl`)                                                                                                    | Depois      | Veja a C18.                                                                                                                                                                                  |
| E13 | Teclas do controle remoto pelo IP Control (`remoteKeyControl`)                                                                                              | Manter (M1) | O primeiro transporte da entidade de controle remoto.                                                                                                                                        |
| E14 | Leitura do modelo e do firmware (`getDeviceInformation`), atualizada todo dia                                                                               | Manter (M1) | Alimenta o registro de dispositivos e zera as capacidades aprendidas quando o firmware muda.                                                                                                 |
| E15 | Opção do usuário para o intervalo de sondagem (5 a 600 s)                                                                                                   | Descartar   | Intervalo fixo. A escala de qualidade pede que as integrações não tornem a sondagem configurável; o `homeassistant.update_entity` existe para os casos especiais.                            |
| E16 | Fila de requisições com prioridade para o usuário, fusão de leituras idênticas, circuit breaker                                                             | Manter (M1) | Um cliente por entrada de configuração, em vez de um por entidade mais uma trava global.                                                                                                     |

### 7.6 Canal de configurações rápidas

| #   | Recurso do fork                                                                                                                                                              | Decisão     | Por quê, e o que fazemos no lugar                                                              |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----------- | ---------------------------------------------------------------------------------------------- |
| F1  | Entradas com os nomes da TV, trocadas pelo ID da fonte                                                                                                                       | Manter (M4) |                                                                                                |
| F2  | Aplicativos da tela inicial e seus ícones                                                                                                                                    | Manter (M4) |                                                                                                |
| F3  | Lista de modos de imagem para a entrada atual                                                                                                                                | Manter (M4) | Alimenta a E1.                                                                                 |
| F4  | Modo de som                                                                                                                                                                  | Manter (M4) | Provavelmente o único caminho local até o "Modo de som" na Q70C. A verificar (V13).            |
| F5  | Seletor de modo de jogo                                                                                                                                                      | Manter (M4) | Provavelmente o único caminho local até o "Modo Jogo" na Q70C. A verificar (V13).              |
| F6  | Mais oito seletores: modo de IA, timer de desligamento, economia de energia, clareza de imagem, otimizador de contraste, tom de cor, espaço de cor, formato de áudio digital | Depois      | Baratos depois que a F4 e a F5 existirem; acrescentados sob demanda, desabilitados por padrão. |
| F7  | Atualizações por push em até um segundo depois de uma mudança feita com o controle remoto                                                                                    | Manter (M4) | Enviadas por push para o coordenador.                                                          |
| F8  | Uma escrita só conta depois que a TV informa o novo valor; "aguardando o OK na tela" é informado                                                                             | Manter (M4) | Como um erro traduzido.                                                                        |
| F9  | Sensor de nível de luz ambiente                                                                                                                                              | Descartar   | Frame.                                                                                         |
| F10 | Um `select` que espelha a lista de fontes do reprodutor de mídia                                                                                                             | Descartar   | Duplicado.                                                                                     |

### 7.7 SmartThings, arte da Frame, extras de front-end

| #   | Recurso do fork                                                                                                                                                                                                                                                  | Decisão   | Por quê                                                                                      |
| --- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------- | -------------------------------------------------------------------------------------------- |
| G1  | SmartThings: OAuth2 e credenciais de aplicativo, vínculo com a entrada do core, seletor de dispositivo, sondagem de status, informações de canal, modo de imagem e de som, ligar, sensores de energia e de potência, iluminância, saída de mídia                 | Descartar | Nuvem, pago. As fontes locais substituem tudo, menos os nomes de canais e a energia.         |
| H1  | Arte da Frame: interruptor do Modo Arte, câmera da obra atual, 27 serviços `art_*`, envio com normalização de imagem, envio em lote, sincronização de pastas, miniaturas, molduras (mattes), filtros, apresentação de slides, brilho, configurações de movimento | Descartar | Só para a Frame; cerca de metade do código do fork e a maior parte da carga de suporte dele. |
| H2  | Identificação de obras com o Google Cloud Vision e APIs de modelos de linguagem                                                                                                                                                                                  | Descartar | APIs de nuvem com chaves do usuário guardadas na entrada de configuração.                    |
| H3  | Dois cartões do Lovelace embutidos, três views HTTP, serviço de logotipos estáticos                                                                                                                                                                              | Descartar | Sem código de front-end e sem endpoints HTTP nesta integração.                               |
| H4  | Modo Arte em TVs que não são Frame                                                                                                                                                                                                                               | Descartar |                                                                                              |

### 7.8 Diagnósticos, problemas, traduções, ferramentas

| #   | Recurso do fork                                                                                             | Decisão         | Por quê, e o que fazemos no lugar                                                                                                            |
| --- | ----------------------------------------------------------------------------------------------------------- | --------------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| I1  | Download dos diagnósticos                                                                                   | Manter (M1)     | Redesenhado: um retrato do protocolo e o mapa de capacidades, com o mascaramento de dados testado por snapshot. O fork já vazou tokens aqui. |
| I2  | Problemas de reparo (falha de OAuth, caminhos antigos de arte, tokens aposentados)                          | Manter (M5)     | O mecanismo, com os nossos próprios problemas ([seção 14.2](#142-reparos-m5)).                                                               |
| I3  | Notificações persistentes para tokens rejeitados, com texto fixo no código em inglês e francês              | Descartar       | Fluxo de reautenticação e reparos, traduzidos.                                                                                               |
| I4  | 36 arquivos de tradução, 5 completos                                                                        | Manter (M1)     | Dois arquivos, `en.json` e `pt-BR.json`, completos em toda release, conferidos por um teste.                                                 |
| I5  | Ferramentas de linha de comando para o IP Control e uma ferramenta de verificação das configurações rápidas | Manter (M0, M4) | Nosso próprio script de captura, escrito a partir do documento de protocolo, com uma captura de energia guiada e reutilização de token.      |
| I6  | Cerca de 750 testes, na maioria sobre o texto do código-fonte                                               | Descartar       | Testes que rodam a integração contra uma TV falsa ([seção 15](#15-estratégia-de-testes)).                                                    |
| I7  | Documentação de códigos de teclas, encadeamento de teclas e IDs de aplicativos                              | Manter (M2)     | Uma seção do README escrita por nós.                                                                                                         |
| I8  | Automações de exemplo e blueprints                                                                          | Depois          | Junto com a regra de documentação "examples", no M5.                                                                                         |

### 7.9 O que o levantamento acrescenta

Recursos e comportamentos que o fork não tem e outros projetos têm
([seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma)). Valem as mesmas
três decisões.

| #   | Recurso                                                                                                                            | Visto em                                          | Decisão         | Por quê, e o que fazemos                                                                                                                                                       |
| --- | ---------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------- | --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| S1  | O certificado da TV fixado no emparelhamento; as requisições recusam um certificado diferente                                      | anjulahettige                                     | Manter (M1)     | O token é a chave da energia da TV; não deve ir para quem quer que responda naquele endereço. Um certificado que mudou abre um fluxo de confirmação, não uma falha silenciosa. |
| S2  | Configuração com um token de acesso que já existe                                                                                  | nenhum                                            | Manter (M1)     | Nossa própria resposta às TVs de um token só: testar e migrar sem tirar o emparelhamento da integração em uso ([Q17](#20-perguntas-em-aberto-para-o-rodrigo)).                 |
| S3  | Outras entradas de configuração da mesma TV são detectadas e listadas                                                              | SamStream                                         | Manter (M1, M5) | Nos diagnósticos a partir do M1; um problema de reparo no M5, quando o emparelhamento está em disputa.                                                                         |
| S4  | Uma captura guiada, só de leitura, de um desligar e de um ligar                                                                    | SamStream                                         | Manter (M0)     | Um modo do script de captura, não uma parte da integração. É assim que o item V1 é executado, e é o que pedimos em um relato de bug.                                           |
| S5  | Resultados de comandos publicados na hora, sem atualização forçada e sem reiniciar o temporizador da sondagem                      | anjulahettige, LocalThings                        | Manter (M1)     | [Seção 10.4](#104-dados-de-runtime-e-coordenadores).                                                                                                                           |
| S6  | Leituras de fundo seguradas durante uma rajada de teclas do controle remoto                                                        | LocalThings                                       | Manter (M1)     | Com limite: a sondagem nunca é adiada por mais de um intervalo.                                                                                                                |
| S7  | Uma mudança de energia que não provocamos é confirmada por uma segunda leitura                                                     | NickWaterton, anjulahettige                       | Manter (M1)     | Um falso "ligado" dispararia automações ([risco R16](#19-riscos)).                                                                                                             |
| S8  | Comandos que precisam da TV ligada são recusados enquanto ela está desligada, menos enquanto ela está ligando, caso em que esperam | LocalThings, anjulahettige                        | Manter (M1)     | A TV responde "ok" a um ajuste de volume em modo de espera e não o aplica; informar sucesso seria errado.                                                                      |
| S9  | O anúncio SSDP "alive" da TV como o evento "ela ligou"                                                                             | LocalThings                                       | Manter (M5)     | Vem com a descoberta. Até lá, a sondagem encontra em até 10 segundos uma TV ligada pelo próprio controle remoto.                                                               |
| S10 | O aplicativo em execução só pelo REST, antes de qualquer emparelhamento do controle remoto                                         | anjulahettige                                     | Manter (M2)     | Já é o método do plano (C9). O levantamento acrescenta que a leitura do status não precisa de um segundo emparelhamento; se isso vale na Q70C faz parte do item V12.           |
| S11 | Um valor que a TV recusa sai da lista oferecida                                                                                    | a integração de soundbar de kjanko, LocalThings   | Manter (M3)     | Só em respostas de "não suportado", e apagado junto com o mapa de capacidades em uma mudança de firmware ([seção 10.8](#108-capacidades)).                                     |
| S12 | Um registro de limites de firmware medidos, uma linha datada para cada um                                                          | samsung-tizen-local                               | Manter (M1)     | `docs/limitations.md`; é também o que a regra `docs-known-limitations` da escala de qualidade pede.                                                                            |
| S13 | Um teste que varre o repositório em busca de dados privados                                                                        | anjulahettige                                     | Manter (M0)     | Endereços, endereços MAC, endereços de e-mail, caminhos da pasta pessoal, tokens, em todos os arquivos rastreados.                                                             |
| S14 | Ligar com a tecla de energia em vez do `powerOn`, porque o `powerOn` abre o Samsung Home em alguns aparelhos                       | anjulahettige                                     | Depois          | Depende do que a Q70C mostra depois do `powerOn` (V19). Uma tecla de alternância vai contra o princípio 6, então exigiria a mesma conferência dupla que eles usam.             |
| S15 | Uma ação que devolve a resposta bruta de um método só de leitura                                                                   | anjulahettige                                     | Depois          | O download dos diagnósticos cobre isso.                                                                                                                                        |
| S16 | Uma entidade `event` que repete toda mudança de estado                                                                             | SamsungSmartTVLocal                               | Descartar       | As mudanças de estado das entidades já disparam automações.                                                                                                                    |
| S17 | Um aplicativo instalado na TV: câmeras, mensagens, notificações na tela                                                            | SamStream, samsung-tizen-local, samsung-tv-notify | Descartar       | Um não objetivo ([seção 3.2](#32-não-objetivos)).                                                                                                                              |
| S18 | O Home Assistant como endpoint SmartThings da TV; OCF                                                                              | SamStream, LocalThings                            | Descartar       | Estado por push ao custo do aplicativo SmartThings, ou uma credencial que a maioria dos donos não consegue obter.                                                              |
| S19 | Controle de soundbar pelo mesmo protocolo                                                                                          | samsung-tizen-local, kjanko                       | Descartar       | Não é uma TV. Uma integração separada, se um dia for desejada.                                                                                                                 |
| S20 | Wake-on-LAN para todos os MACs que a TV informa, em todos os endereços de broadcast                                                | LocalThings                                       | Depois          | Junto com a B7.                                                                                                                                                                |

## 8. A primeira TV-alvo

**Samsung QN65Q70CAGXZD**, uma QLED de 2023 (Q70C) com Tizen, ligada por cabo.

### 8.1 Fatos do briefing (comprovados em 2026-12-22)

- Wake-on-LAN, DIAL e HDMI-CEC não a despertam. Para o Wake-on-LAN, o
  levantamento dá o motivo: com o IP Remote habilitado, o adaptador de rede
  nunca dorme, então não há nada para um pacote mágico despertar
  ([seção 6.3](#63-fatos-que-mais-de-um-projeto-relata)). Uma ressalva, também
  do levantamento: o briefing não diz de qual máquina o pacote mágico foi
  enviado, e um projeto descobriu que a rede do WSL2 não repassa broadcasts
  limitados. Se o teste foi enviado da máquina de desenvolvimento com WSL2, ele
  deve ser repetido a partir do host do Home Assistant antes de o Wake-on-LAN
  ser descartado de vez. Nada neste plano depende da resposta.
- O IP Control na porta 1516 continua aberto em modo de espera e liga a TV em
  cerca de 6 segundos.
- Pelo IP Control, algumas configurações estão indisponíveis neste modelo: modo
  de som ("Modo de som"), modo de jogo ("Modo Jogo"), brilho de pico ("Brilho de
  pico"), remasterização HDR automática ("Remasterização HDR automática"). O
  mapeamento de tons HDR ("Mapeamento de tons HDR") é lido como desconhecido.
- Em modo de espera, a TV responde nas portas 8001 e 1516, e não na 8002.
- As entidades de hoje são `media_player.tv` e `remote.tv`.

### 8.2 Fatos da leitura REST (2026-12-22, TV ligada)

`GET http://<tv>:8001/api/v2/` respondeu em 3 ms com 1.328 bytes.

| Campo                                    | Valor             | O que significa para o desenho                                                                                                                                                                       |
| ---------------------------------------- | ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `device.modelName`                       | `QN65Q70CAGXZD`   | `model` no registro de dispositivos.                                                                                                                                                                 |
| `device.model`                           | `23_PTML_QTV_T09` | `model_id` no registro de dispositivos; o prefixo de ano `23` é uma pista aproveitável, nunca uma barreira.                                                                                          |
| `device.PowerState`                      | `on`              | O campo existe, então o estado de energia pode ser lido sem emparelhamento e sem WebSocket. O valor em modo de espera está a verificar (V2).                                                         |
| `device.id`, `device.duid`, `device.udn` | um único UUID     | O ID único da entrada de configuração.                                                                                                                                                               |
| `device.name`                            | `TV`              | Nome padrão do dispositivo, oferecido na configuração.                                                                                                                                               |
| `device.networkType`                     | `wired`           |                                                                                                                                                                                                      |
| `device.wifiMac`                         | um endereço MAC   | É idêntico ao endereço MAC que a TV usa hoje na rede cabeada (comparado com a tabela ARP). Neste modelo, portanto, o campo serve como o MAC de rede do dispositivo. A confirmar no menu da TV (V15). |
| `device.firmwareVersion`                 | `Unknown`         | O firmware precisa vir do `getDeviceInformation` do IP Control.                                                                                                                                      |
| `device.TokenAuthSupport`                | `true`            | O canal do controle remoto precisa do fluxo de token (M2).                                                                                                                                           |
| `device.FrameTVSupport`                  | `false`           | Sem Modo Arte.                                                                                                                                                                                       |
| `device.OS`                              | `Tizen`           | Aqui, uma string. O fork viu uma lista em outros modelos; nunca o repassamos ao registro de dispositivos.                                                                                            |
| `device.Language`, `device.countryCode`  | `pt_BR`, `BR`     | Os rótulos das configurações rápidas vão chegar em português (M4).                                                                                                                                   |
| `device.resolution`                      | `3840x2160`       | Só para os diagnósticos.                                                                                                                                                                             |
| `version`                                | `2.0.25`          | Versão da API REST.                                                                                                                                                                                  |

### 8.3 O que isso significa

- A integração do core não consegue ligar esta TV. A nossa consegue, desde que a
  porta 1516 responda em modo de espera.
- **O único risco em aberto para ligar a TV.** O próprio
  [Consumer IP Control Worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
  da Samsung ("as of 2023") diz: "After approximately 1 minute the TV will go
  offline and will no longer accept IP commands. During this state a WoL command
  must be sent to turn the TV On", e sugere enviar tanto o comando de ligar por
  IP quanto o Wake-on-LAN. Isso contradiz o que foi visto hoje na Q70C, onde o
  Wake-on-LAN não faz nada e a 1516 respondeu em modo de espera. Duas coisas
  poderiam explicar isso: este modelo mantém a rede acordada, ou a integração
  instalada hoje a mantém acordada ao sondar a porta 1516 a cada 10 segundos. O
  levantamento torna a primeira explicação a mais provável: dois outros projetos
  relatam que um aparelho de 2023 e um de 2025 mantêm a porta 1516 aberta em
  modo de espera, e que as Frames de 2022 em diante também, enquanto a Frame de
  2021 não ([seção 6.3](#63-fatos-que-mais-de-um-projeto-relata)). Um teste de
  uma noite em modo de espera, com e sem sondagem, ainda é o que decide (V1).
  Todo o resto deste plano é rotina; este é o teste a fazer primeiro.
- O modo de som e o modo de jogo são inalcançáveis pelo IP Control neste modelo.
  O canal de configurações rápidas (M4) é o caminho candidato. Uma coisa mais
  barata para tentar antes: outro projeto descobriu que o modo de som pelo IP
  Control só funciona enquanto os alto-falantes da própria TV estão selecionados
  (V20).
- O emparelhamento da TV pode ser exclusivo. Quatro projetos relatam TVs que
  guardam um único token de IP Control, de modo que um novo emparelhamento
  desconecta o controlador anterior. Nesta TV, o controlador anterior é a
  integração em uso hoje. Até o item V17 dizer o contrário, nada emparelha com
  esta TV sem o Rodrigo saber o que isso custa
  ([seção 10.7](#107-emparelhamento-e-tokens)).

## 9. Fatos de protocolo que servem de base para a implementação

Esta seção é a especificação para quem escrever o código. Ela lista só fatos.
Antes de o código do M1 ser mesclado, os mesmos fatos são capturados na Q70C e
escritos em `docs/protocol.md`, com as capturas como fixtures.

A Samsung não publica documentação do formato das mensagens na rede de nenhum
desses protocolos para TVs de consumo. O que existe oficialmente é o
[Consumer IP Control Worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
(configurações da TV, pop-up de emparelhamento, orientações para ligar, nove
"Control Partners") e uma
[lista de comandos IP de 2023](https://image-us.samsung.com/SamsungUS/samsungbusiness/resources/pdfs/ip-command-list/IP-Command-List_2023.pdf)
(os comandos e as faixas de valores, sem o formato das mensagens). O formato das
mensagens é conhecido pelo trabalho da comunidade: a
[referência de protocolo](https://github.com/TheFab21/ha-samsungtv-smart/blob/9.19.0/IP_Control_Protocol_Reference.md)
e as notas de captura do fork, a
[biblioteca samsungtvws](https://github.com/xchwarze/samsung-tv-ws-api) e a
[pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236) dela,
a integração do core e os documentos dos projetos da
[seção 6](#6-outras-integrações-o-que-aproveitar-de-cada-uma). Quando um fato
abaixo vem de um desses projetos, o projeto é citado.

### 9.1 Portas

| Porta | Protocolo                                                       | Emparelhamento                  | Aberta em modo de espera na Q70C | Usada a partir de |
| ----- | --------------------------------------------------------------- | ------------------------------- | -------------------------------- | ----------------- |
| 8001  | REST por HTTP em `/api/v2/`, WebSocket (sem TLS)                | nenhum para o REST              | sim                              | M1                |
| 8002  | REST por HTTPS, WebSocket (TLS, autoassinado), o fluxo de token | pop-up na tela, token           | não                              | M2                |
| 1516  | IP Control: JSON-RPC 2.0 sobre HTTPS (autoassinado)             | pop-up na tela, token de acesso | sim (hoje; veja V1)              | M1                |
| 1515  | O mesmo serviço nos modelos de 2019 e anteriores                | o mesmo                         | não se aplica                    | depois            |
| 9197  | UPnP / DLNA (RenderingControl, AVTransport)                     | nenhum                          | não conferido                    | depois            |
| 8080  | DIAL                                                            | nenhum                          | não desperta a TV                | não               |
| 9     | Pacote mágico do Wake-on-LAN (broadcast UDP)                    | nenhum                          | não desperta a TV                | depois            |

A divisão entre as portas de 2019 e anteriores e as de 2020 em diante é uma
afirmação da própria Samsung: "In 2020 there was a one time 'port address'
change. Thus, there are two basic compatible groups (2019 and previous, and 2020
forward)" (worksheet).

### 9.2 REST (porta 8001)

- `GET /api/v2/` devolve um JSON com um objeto `device` (os campos estão na
  [seção 8.2](#82-fatos-da-leitura-rest-2026-12-22-tv-ligada)) e, no nível
  superior, `id`, `name`, `version`, `type`, `uri`, `isSupport` (um documento
  JSON dentro de uma string).
- `device.PowerState` é `on` ou `standby` nos modelos que o informam. O core se
  apoia nele pelo mesmo motivo que nós: "On some TVs, opening a websocket turns
  on the TV"
  ([código-fonte do core](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/components/samsungtv/bridge.py)).
- Aplicativos: `GET /api/v2/applications/<id>` devolve
  `{id, name, running, visible, version}`, ou 404 para um ID desconhecido;
  `POST` abre, `DELETE` fecha. Em muitos aparelhos de 2022 em diante, a abertura
  é aceita e não faz nada; em alguns, é o único método que funciona (fork,
  referências a issues nas notas de versão dele). Por isso verificamos toda
  abertura lendo o status.
- Uma leitura logo depois de um pop-up de emparelhamento ser aceito pode
  estourar o timeout uma vez (fork, S90C de 2023). A configuração tenta de novo
  três vezes, com dois segundos de intervalo.

### 9.3 IP Control (porta 1516)

**Como habilitar na TV** (worksheet): Settings > All Settings > Connection >
Network > Expert Settings > **IP Remote** > Enable, e **Power On with Mobile** >
On. Na Q70C, a opção IP Remote só aparece depois que Power On with Mobile está
ligado. A Samsung também recomenda um endereço fixo.

**Transporte.** HTTPS `POST /` com `Content-Type: application/json` e também
`Accept: application/json`; sem eles, alguns aparelhos respondem HTTP 400
(samsung-tizen-local). O certificado é autoassinado, com o nome comum "Samsung
IP Control" em um aparelho (a revisão da pull request 236); se ele é o mesmo em
todas as TVs e se sobrevive a um reinício está a verificar (V21). O corpo é uma
requisição [JSON-RPC 2.0](https://www.jsonrpc.org/specification):
`{"jsonrpc": "2.0", "id": 1, "method": "<name>", "params": {"AccessToken": "<token>", ...}}`.
O `id` da resposta pode voltar como string (anjulahettige, um aparelho de 2025),
então os ids são comparados como texto. O servidor atende **uma conexão por
vez** e derruba as que se sobrepõem (fork, medido em vários modelos). As
chamadas normais respondem em 0,1 a 0,3 s, e o `getTVStates` em cerca de 0,5 s
(fork, Frame de 2026).

**Emparelhamento.** O `createAccessToken` é enviado sem `params`. A TV mostra
"IP Remote: Your permission is required to connect your device to this TV" com
Allow, Deny, Close (worksheet), e responde `{"result": {"AccessToken": "..."}}`
assim que Allow é escolhido. Fatos que moldam o fluxo:

- A TV precisa estar ligada e mostrando conteúdo normal (worksheet: "Make sure
  the TV is On!"). Dois projetos acrescentam: antes, feche o Samsung Home e
  mostre uma imagem de HDMI ou um canal.
- O pop-up fica na tela por cerca de 30 segundos. Cada chamada mostra um pop-up
  novo, por isso o método só é chamado quando o usuário pediu para emparelhar
  (SamStream).
- O token sobrevive a reinícios da TV e funciona com a TV em modo de espera.
- **O token pode ser o único.** Quatro projetos relatam que um novo
  emparelhamento invalida o token anterior: uma Q70R de 2019, uma S95C de 2023,
  uma QN85D de 2024 e uma QN90D de 2024
  ([seção 6.3](#63-fatos-que-mais-de-um-projeto-relata)). As notas do fork
  apontam no sentido contrário para algum firmware: um erro -32011, "All
  AccessToken occupied", implica mais de uma vaga. Qual dos dois vale na Q70C é
  o item V17. Até lá, supomos que é um só.
- Segundo notas de drivers de integradores citadas pelo fork, duas respostas
  Deny bloqueiam o controlador, e o token fica preso ao endereço MAC do
  controlador. Tratamos as duas coisas como verdadeiras até serem testadas (V3,
  V17): nunca tentar o emparelhamento de novo automaticamente, e avisar no
  fluxo.

**Leitura e escrita.** Um método chamado só com o token lê; com mais um membro,
ele escreve. A maioria das respostas de escrita devolve o valor aplicado.

| Método                                                                                    | Parâmetro e valores                                                               | Observações                                                                                                                                                                                                                                                                                                                                            |
| ----------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| `powerControl`                                                                            | `power`: `powerOn`, `powerOff`, `reboot`                                          | A leitura responde `powerOn` ou `powerOff`, também em modo de espera. O `powerOn` é idempotente. Em modo de espera, um aparelho pode responder ao `powerOn` com -32002, ou derrubar a conexão, e ligar mesmo assim (anjulahettige).                                                                                                                    |
| `getTVStates`                                                                             | só leitura                                                                        | `volume`, `mute`, `inputSource`, `pictureMode`, `soundMode`, `speakerSelect`, `pictureSize`. Os valores não são confiáveis em modo de espera: leia a energia primeiro, e mais nada enquanto a TV estiver desligada. O `inputSource` continua na entrada HDMI que está por baixo enquanto o Samsung Home ou um aplicativo está na tela (anjulahettige). |
| `getDeviceInformation`                                                                    | só leitura                                                                        | `modelID`, `FWVersion`, `serialNumber`.                                                                                                                                                                                                                                                                                                                |
| `getVideoStates`                                                                          | só leitura                                                                        | Contraste, brilho, nitidez, cor e matiz em uma única resposta.                                                                                                                                                                                                                                                                                         |
| `directVolumeControl`                                                                     | `volume`: 0 a 100                                                                 | Recusado enquanto o som vai para algumas saídas externas, nas quais a TV também informa volume 0. Em modo de espera, recebe "ok" e não é aplicado (anjulahettige).                                                                                                                                                                                     |
| `volumeUpDnControl`                                                                       | `control`: `volumeUp`, `volumeDn`                                                 |                                                                                                                                                                                                                                                                                                                                                        |
| `muteControl`                                                                             | `mute`: `muteOn`, `muteOff`                                                       |                                                                                                                                                                                                                                                                                                                                                        |
| `inputSourceControl`                                                                      | `inputSource`: `TV`, `HDMI1` a `HDMI4`                                            | Não implementado em algumas Frames; funciona em uma S90C de 2023 (fork).                                                                                                                                                                                                                                                                               |
| `remoteKeyControl`                                                                        | `remoteKey`: veja abaixo                                                          | Uma tecla por requisição.                                                                                                                                                                                                                                                                                                                              |
| `pictureModeControl`                                                                      | `pictureMode`: `Dynamic`, `Standard`, `Natural`, `Movie`, `FilmmakerMode`, `Eco`… | A leitura acrescenta um sufixo enquanto conteúdo HDR ou de PC é reproduzido (`StandardHDR`), e nesse caso só o nome com sufixo é aceito. Nenhum método lista os modos que uma TV oferece.                                                                                                                                                              |
| `backlightControl`                                                                        | `backlight`: 0 a 50                                                               | Guardado por modo de imagem, e separadamente para SDR e HDR. Uma leitura feita até cerca de 5 s depois de uma troca de modo pode devolver o valor da outra variante (fork, S90C de 2023).                                                                                                                                                              |
| `contrastControl`, `brightnessControl`, `sharpnessControl`, `colorControl`, `tintControl` | 0 a 50, -5 a 5, 0 a 20, 0 a 50, -15 a 15                                          | Recusados em alguns modos de imagem.                                                                                                                                                                                                                                                                                                                   |
| `colorToneControl`                                                                        | `Cool`, `Standard`, `Warm1`, `Warm2`                                              |                                                                                                                                                                                                                                                                                                                                                        |
| `soundModeControl`                                                                        | `soundMode`: `Standard`, `Amplify`, outros que a TV informa                       | Indisponível na Q70C (briefing). Em um aparelho de 2019, só funciona com os alto-falantes da própria TV (samsung-tizen-local); a testar na Q70C (V20).                                                                                                                                                                                                 |
| `speakerSelectControl`, `externalSpeakerControl`                                          | `Internal`, `External`, lista de dispositivos                                     |                                                                                                                                                                                                                                                                                                                                                        |
| Configurações avançadas                                                                   | um método `<name>Control` para cada uma                                           | Auto Motion Plus, aplicar configurações de imagem, brilho de pico, otimizador de contraste, mapeamento de tons HDR, remasterização HDR automática, otimização de brilho, iluminação por movimento, economia de energia automática, solução de economia de energia, modo de jogo.                                                                       |
| `directAccessControl`                                                                     | `applicationName`, `url`                                                          | Abre o navegador em uma URL nos aparelhos de 2023 a 2025.                                                                                                                                                                                                                                                                                              |
| `directChannelControl`, `channelUpDnControl`                                              | sintonizador                                                                      | Depois.                                                                                                                                                                                                                                                                                                                                                |

Nomes das teclas para o `remoteKeyControl` (referência do fork): `power`,
`cursorUp`, `cursorDn`, `cursorLeft`, `cursorRight`, `enter`, `return`, `exit`,
`menu`, `firstScreen` (Home), `play`, `pause`, `stop`, `fastforward`, `rewind`,
`number0` a `number9`, `dash`, `caption`, `red`, `green`, `yellow`, `blue`,
`channelUp`, `channelDn`, `volumeUp`, `volumeDn`. O conjunto disponível na Q70C
está a verificar (V9).

**Erros.** Existem dois formatos, e os dois precisam ser interpretados: o objeto
`error` do JSON-RPC, e um `{"code": ..., "message": ...}` direto no nível
superior. Os códigos de -32700 a -32600 são os padrão do JSON-RPC; de -32000 a
-32099 é a faixa que a especificação reserva para erros de servidor definidos
pela implementação, e a Samsung põe o motivo real em `error.data`.

| Código                 | Significado                                | O que fazemos                                                                                                                                                                                              |
| ---------------------- | ------------------------------------------ | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| -32010                 | Unauthorized                               | Token rejeitado: parar de usá-lo, iniciar a reautenticação.                                                                                                                                                |
| -32700 com um token    | "Parse error" (na prática: token obsoleto) | O mesmo que no -32010.                                                                                                                                                                                     |
| -32011                 | Todos os tokens de acesso ocupados         | Erro de emparelhamento com instruções para remover um dispositivo na TV. Não visto em aparelhos de um token só.                                                                                            |
| -32001                 | Not supported model                        | O único código que marca uma capacidade como não suportada de forma permanente.                                                                                                                            |
| -32000, -32002, -32003 | Unknown, Failed, Invalid operation         | Recusado no estado atual (modo de imagem, entrada, áudio externo, uma entrada sem nada conectado). Entidade indisponível ou erro; perguntar de novo mais tarde. Só no `powerOn`, o -32002 não é uma falha. |
| -32601                 | Method not found                           | Não suportado, **ou** indisponível neste momento (modo de espera, modo ambiente). Nunca é lembrado como permanente.                                                                                        |
| -32602                 | Invalid params                             | Bug nosso ou um valor desconhecido: levantar a exceção, registrar no log uma vez.                                                                                                                          |

### 9.4 WebSocket do controle remoto (porta 8002, M2)

- `wss://<tv>:8002/api/v2/channels/samsung.remote.control?name=<base64 name>&token=<token>`.
  O fluxo de token só existe na porta TLS. A porta 8001 pode concluir o
  handshake, e até entregar um token, e depois recusá-lo em tempo de execução
  (fork).
- A primeira mensagem é o evento `ms.channel.connect`, com o token em
  `data.token` em um emparelhamento novo. `ms.channel.unauthorized`,
  `ms.channel.timeOut` e `ms.error` são recusas. Reconectar em laço depois de
  uma recusa faz a TV mostrar o pop-up de novo e de novo, por isso uma recusa
  pausa o canal.
- Teclas: método `ms.remote.control` com `Cmd` (`Click`, `Press`, `Release`),
  `DataOfCmd` (um código `KEY_*`), `Option: "false"`,
  `TypeOfRemote: "SendRemoteKey"`. Texto: `SendInputString` com o texto em
  base64, depois `SendInputEnd`; só alcança campos de texto nativos do Tizen.
- Uma tecla mantida pressionada é Press, espera, Release na **mesma** conexão.
  Se a conexão fechou durante a espera, o Release nunca é enviado em uma conexão
  nova: em uma TV que está entrando em modo de espera, isso a desperta de novo
  (fork).
- Aplicativos: `ed.installedApp.get` lista os aplicativos instalados (alguns
  modelos nunca respondem); `ms.application.get`, `ms.application.start` e
  `ms.application.stop` no canal de controle; `ed.apps.launch` no canal do
  controle remoto.
- A TV envia pings de WebSocket e espera pongs; ela não responde aos nossos.
- As TVs Samsung recusam este WebSocket vindo de outra sub-rede ou VLAN
  ([documentação do core](https://www.home-assistant.io/integrations/samsungtv/)).
- `KEY_POWER` é uma tecla de alternância; nos aparelhos de 2016 em diante,
  `KEY_POWEROFF` é `KEY_POWER` (documentação do core).

### 9.5 Canal de configurações rápidas (portas 8002 e 8001, M4)

O canal local que o aplicativo móvel da própria Samsung usa, descrito nas notas
de versão do fork como um canal que exige "no pairing and no cloud account".

- `wss://<tv>:8002/api/v2/channels/com.samsung.tv.mobilebff?name=<base64 name>`,
  depois `ws` sem TLS na 8001. Sem token, sem pop-up (fork, Frame de 2024). Só
  existe enquanto a TV mostra conteúdo normal.
- As requisições são embrulhadas duas vezes: `ms.channel.emit` com o evento
  `/sec/tv/appdata/mobilebff` e, dentro, uma string JSON
  `{"version": "0.2", "id": "<request>", "seqId": "<n>", "params": {...}}`.
- Leituras: `get.settings.data` (cerca de vinte "layers", como
  `s/setting.layer.soundmode`, cada uma com elementos, rótulos no idioma do menu
  da TV e o índice atual), `get.extsources` (as entradas conectadas, com os
  títulos da TV e um `sourceId` como `...@HDMI3`), `get.apptiles` (os
  aplicativos da tela inicial), `get.icon` (um PNG de 152x152).
- Escritas: `set.settings.data`, `launch.extsource`, `launch.app`.
- Pushes: `event.setting.update` em cerca de um segundo depois de uma mudança;
  `notify.update` a cada poucos segundos, o que é ruído.
- Uma escrita respondida com "ok" não está aplicada enquanto a TV não informa o
  novo valor. A TV também responde "ok" quando está esperando um OK na tela, ou
  quando a opção não é mais oferecida.
- As entradas são identificadas pelo `sourceId`, nunca pelo título: a TV
  renomeia as entradas quando um aparelho liga, e uma entrada pode ter o mesmo
  título de um aplicativo ("Apple TV").

### 9.6 UPnP, DIAL, Wake-on-LAN

- **UPnP**
  ([arquitetura de dispositivos e especificações de serviços](https://openconnectivity.org/developer/specifications/upnp-resources/upnp/)):
  a TV é um renderizador DLNA na porta 9197; o `RenderingControl` dá volume e
  mudo. O core o usa para o volume. Só precisamos dele para TVs sem IP Control
  (depois).
- **DIAL**
  ([especificação](http://www.dial-multiscreen.org/dial-protocol-specification)):
  abertura de aplicativos por HTTP na porta 8080. Não desperta a Q70C. Não é
  usado.
- **Wake-on-LAN** ([visão geral](https://en.wikipedia.org/wiki/Wake-on-LAN)): um
  broadcast UDP de 6 bytes `FF` e 16 repetições do endereço MAC. O Home
  Assistant tem uma
  [integração `wake_on_lan`](https://www.home-assistant.io/integrations/wake_on_lan/)
  com uma ação `send_magic_packet`. Não desperta a Q70C. Depois, para outros
  modelos; o pacote precisa ser endereçado ao MAC da interface em uso
  (worksheet: o MAC cabeado quando a TV está ligada por cabo).

## 10. Arquitetura

### 10.1 Princípios

1. **Um único dono da verdade.** Um objeto de runtime por entrada de
   configuração guarda os clientes e o coordenador. As entidades leem o
   coordenador e chamam o runtime; nenhuma entidade lê o estado de outra
   entidade, procura a si mesma no registro ou monta o próprio cliente. (No
   fork, cada seletor, número e interruptor monta o próprio cliente de IP
   Control e sonda por conta própria; uma trava global foi acrescentada depois,
   para impedir que colidissem.)
2. **Só asyncio.** Sem threads, sem sockets bloqueantes, sem `requests`, sem
   `websocket-client`.
3. **Desligado é um estado, não uma falha.** Uma TV em modo de espera produz um
   dado ("desligado"), não um `UpdateFailed`.
4. **Nunca adivinhar pelo modelo ou pelo ano.** Uma capacidade é o que esta TV
   respondeu. Desconhecido não é "não".
5. **Uma escrita está feita quando a TV diz que está.** O valor esperado é
   mostrado na hora e marcado como pendente; uma leitura desse valor o confirma
   ou o corrige; um valor pendente expira.
6. **Nenhuma tecla de alternância é enviada na dúvida.** `KEY_POWER` não é um
   jeito de ligar uma TV, nem uma reserva para quando um desligamento não pode
   ser confirmado.
7. **O que a TV nos ensina em tempo de execução não recarrega a entrada.**
8. **A uma TV desligada só se diz uma coisa: ligue.** Os comandos que precisam
   da TV ligada são recusados com um erro claro, em vez de serem enviados,
   porque em modo de espera a TV responde "ok" a alguns deles e não faz nada.
9. **O token vai para um único certificado, e o emparelhamento é iniciado por
   uma pessoa.** O certificado visto no emparelhamento é o único para o qual o
   token é enviado, e nada emparelha com a TV por conta própria.

### 10.2 Módulos

Seguindo a
[estrutura de arquivos de integrações](https://contributors.home-assistant.io/core/integrations/file-structure/).
O domínio aparece aqui como `smart_tv`, enquanto a
[Q1](#20-perguntas-em-aberto-para-o-rodrigo) não é respondida.

```text
custom_components/smart_tv/
├── __init__.py            async_setup (ações), setup / unload / remove de uma entrada
├── manifest.json
├── const.py               domínio, tempos, padrões
├── config_flow.py         usuário, emparelhamento, reautenticação, reconfiguração; descoberta (M5); opções (M2)
├── runtime.py             SmartTvRuntime: clientes, coordenadores, capacidades, store
├── coordinator.py         TvStateCoordinator (M1), TvSettingsCoordinator (M3)
├── power.py               máquina de estados de energia, sequências de ligar e de desligar
├── capabilities.py        mapa de capacidades de três estados e suas regras
├── store.py               Store versionado: capacidades, caches de aplicativos e de entradas
├── entity.py              entidade base: informações do dispositivo, disponibilidade, auxiliar de comandos
├── media_player.py        M1
├── remote.py              M1
├── binary_sensor.py       M1 (diagnóstico)
├── select.py              M3, M4
├── number.py              M3
├── switch.py              M3
├── button.py              M3
├── services.py            ações da integração (a partir do M2), registradas em async_setup
├── services.yaml
├── diagnostics.py         M1
├── repairs.py             M5
├── icons.json
├── quality_scale.yaml     nossa autoavaliação (seção 17)
├── brand/                 icon.png, icon@2x.png, dark_icon.png, dark_icon@2x.png
├── translations/          en.json, pt-BR.json
└── samsung/               pacote do protocolo de rede; não importa nada de homeassistant
    ├── errors.py          um tipo de exceção por classe de falha
    ├── models.py          visões tipadas e validadas das respostas da TV
    ├── rest.py            RestClient (M1)
    ├── ip_control.py      IpControlClient (M1)
    ├── remote_channel.py  RemoteChannel (M2)
    └── quick_settings.py  QuickSettingsChannel (M4)
```

O pacote `samsung/` é o único lugar que conhece o protocolo de rede. Ele recebe
uma `aiohttp.ClientSession` e um host, devolve modelos tipados, levanta erros
tipados e pode ser testado sem o Home Assistant. Se um dia a integração ganhar
uma segunda marca, ou se quisermos os clientes no PyPI (a regra
`dependency-transparency` da escala de qualidade prefere uma biblioteca
publicada), essa fronteira já existe.

### 10.3 Clientes de protocolo

**Nossos, sem nenhum requirement** (`"requirements": []`). Motivos:

- O IP Control e o canal de configurações rápidas não estão no `samsungtvws`
  3.0.7; lá, o cliente de IP Control é uma pull request aberta. A parte que
  reaproveitaríamos (uma conexão WebSocket e algumas mensagens JSON) é pequena.
- O `samsungtvws` instala o `websocket-client` e o `requests`, que nunca
  usaríamos, e o core o fixa em uma versão exata para a própria integração; uma
  versão fixada diferente da nossa parte trocaria a biblioteca por baixo da
  `samsungtv` do core.
- As regras do nível Platina da escala de qualidade pedem uma dependência
  assíncrona, a injeção da sessão web do Home Assistant e tipagem estrita.
  Nossos clientes atendem às três por construção.
- Os testes precisam roteirizar a TV na fronteira do transporte. Isso é simples
  quando o cliente é nosso.

O custo é que cabe a nós lidar com as manias da Samsung. Elas estão listadas na
[seção 9](#9-fatos-de-protocolo-que-servem-de-base-para-a-implementação), e cada
uma ganha um teste.

**TLS: o certificado é fixado.** O certificado da TV é autoassinado, então não
pode ser verificado junto a uma autoridade, e quase todo controlador para essas
TVs aceita qualquer certificado que responda. Nós, em vez disso, o fixamos no
primeiro uso, como faz a integração de anjulahettige:

- Durante a configuração, o fluxo abre uma conexão sem token, lê o certificado e
  guarda a impressão digital SHA-256 dele junto com a entrada.
- A partir daí, toda requisição à porta 1516 é feita com
  `ssl=aiohttp.Fingerprint(<digest>)`, os 32 bytes do SHA-256. O aiohttp confere
  a impressão digital logo depois do handshake TLS, enquanto a conexão está
  sendo estabelecida, portanto antes de a requisição e o token serem escritos
  ([documentação do aiohttp](https://docs.aiohttp.org/en/stable/client_advanced.html);
  a ordem foi conferida no código-fonte do aiohttp 3.14.5, a versão que o Home
  Assistant 2026.12.3 fixa). O WebSocket na porta 8002 recebe o mesmo tratamento
  no M2, com a própria impressão digital; o `ws_connect` aceita o mesmo
  argumento.
- Um certificado diferente levanta `aiohttp.ServerFingerprintMismatch`. (O
  exemplo na documentação do aiohttp o chama de `FingerprintMismatch`; o pacote
  não tem esse nome.) O cliente para de enviar, e o usuário é convidado a
  confirmar o novo certificado ([seção 11.4](#114-reautenticação-m1)). Nada é
  aceito em silêncio. Uma armadilha: essa exceção é uma subclasse dos erros de
  conexão do aiohttp, por isso o cliente a captura antes do tratamento que
  transforma uma conexão que falhou em "a TV está inacessível". Um teste cobre
  essa ordem.
- A sessão continua sendo a compartilhada do Home Assistant
  (`async_get_clientsession(hass, verify_ssl=False)`); a impressão digital é
  passada em cada requisição.

A fixação só funciona se a TV mantiver o certificado entre reinícios. Esse é o
item V21, e o script de captura registra a impressão digital em toda execução,
do M0 em diante. Se a Q70C acabar gerando um certificado novo a cada
inicialização, não fixamos, e o README diz isso. Para aparelhos anteriores a
2020 com Diffie-Hellman fraco (depois), o Home Assistant já oferece
`async_create_clientsession(..., ssl_cipher=SSLCipherList.INSECURE)`.

**`IpControlClient`.**

- Uma requisição em andamento por vez, cada uma em sua própria conexão
  (`Connection: close`), até que o keep-alive se prove seguro na Q70C (V10).
- Duas classes de prioridade: os comandos de um usuário ou de uma automação
  passam à frente das leituras de fundo que estão na fila. (No fork, uma trava
  em ordem de chegada chegou a deixar o comando de energia de um usuário atrás
  de 14 a 36 segundos de sondagens enfileiradas.)
- Leituras idênticas e sem parâmetros que estão na fila no mesmo momento
  compartilham uma única requisição. Uma escrita nunca é compartilhada, e uma
  leitura enfileirada antes de uma escrita nunca é respondida com um resultado
  posterior a ela.
- Circuit breaker: uma falha de transporte que levou um segundo ou mais faz as
  leituras de fundo enfileiradas falharem de imediato por 10 segundos. Comandos,
  emparelhamento e tudo o que é iniciado pelo usuário continuam indo para a
  rede. Uma conexão recusada não custa nada e não abre nada; qualquer resposta,
  mesmo um erro, fecha o circuit breaker.
- Timeouts: 5 s por comando, 30 s para o emparelhamento, 2 s para a verificação
  de energia enquanto se acredita que a TV está desligada.
- Os erros são mapeados para tipos de exceção exatamente como na tabela da
  [seção 9.3](#93-ip-control-porta-1516).
- As respostas são conferidas antes de serem aceitas: o `id` precisa ser o da
  requisição, comparado como texto; um corpo maior que 64 KiB é recusado; texto
  que veio da TV vai só para o log de depuração e nunca é copiado para uma
  mensagem de exceção.
- Um `powerOn` respondido com -32002, ou cuja conexão cai, é devolvido como
  "enviado, não confirmado", e não levantado como exceção: quem decide é a
  sequência de energia ([seção 10.6](#106-ligar-e-desligar)).
- O token nunca aparece em uma linha de log, em uma mensagem de exceção ou em
  uma chave de cache.

**`RestClient`.** `GET /api/v2/` e os endpoints de aplicativos, com timeouts
curtos e um modelo `DeviceInfo` já interpretado.

**`RemoteChannel` (M2).** Um WebSocket, aberto sob demanda e mantido enquanto a
TV está ligada, nunca aberto para uma TV em modo de espera. Responde aos pings
da TV. Uma recusa (`ms.channel.unauthorized`, `ms.channel.timeOut`) pausa o
canal e pede reautenticação; ele não reconecta em laço.

**`QuickSettingsChannel` (M4).** Um WebSocket, só enquanto a TV está ligada e
mostrando conteúdo normal. As requisições são casadas com as respostas pelo
`seqId`. Os pushes são encaminhados ao coordenador. Depois de três recusas, ele
fica fechado até a entrada ser recarregada.

### 10.4 Dados de runtime e coordenadores

- `entry.runtime_data` guarda um `SmartTvRuntime`
  (`type SmartTvConfigEntry = ConfigEntry[SmartTvRuntime]`), como pede a
  [documentação de entradas de configuração](https://contributors.home-assistant.io/core/integrations/config-entries/)
  ("Do not use hass.data").
- **`TvStateCoordinator`** (`DataUpdateCoordinator[TvState]`, a cada 10 s, o
  mesmo intervalo que o core usa). `TvState` é uma dataclass congelada: energia,
  volume, mudo, entrada, aplicativo em execução, modo de imagem, modo de som,
  saída de som e, para cada grupo, o momento em que foi lido.
  `always_update=False`, então as entidades só são gravadas quando algo mudou
  ([busca de dados](https://contributors.home-assistant.io/core/integrations/fetching-data/)).
- **`TvSettingsCoordinator`** (M3, a cada 30 s): os números de imagem e as
  configurações avançadas. Um coordenador só sonda enquanto tem listeners,
  então, com essas entidades desabilitadas (o padrão para a maioria delas), ele
  não custa nada.
- Um ciclo de sondagem do coordenador de estado:
  1. Verificação de energia ([seção 10.5](#105-estado-de-energia)).
  2. Se ligada: um `getTVStates`. A partir do M2, o aplicativo em execução
     (status REST dos aplicativos selecionados, com limite de frequência).
  3. Se não está ligada: mais nada. Nenhum WebSocket é aberto, nenhuma
     configuração é lida.
- **Depois de um comando.** O valor esperado entra no `TvState` na hora, marcado
  como pendente, e os listeners são avisados. Uma leitura então o confirma: um
  `getTVStates` um segundo depois do último comando de uma rajada (um controle
  deslizante de volume sendo arrastado causa uma leitura, não vinte), e mais uma
  em +3 s se a primeira não bateu. Um valor pendente que não é confirmado em até
  5 s é substituído pelo que a TV informa. Um comando novo para o mesmo valor
  cancela a confirmação do anterior. As teclas do controle remoto não mudam nada
  que acompanhamos e não causam leitura.
- **Nenhuma atualização forçada, e nem um comando nem um push reiniciam o
  temporizador da sondagem.** O estado mesclado é publicado definindo os dados
  do coordenador e chamando `async_update_listeners()`. O
  `async_set_updated_data` não é usado para isso: ele cancela a atualização
  agendada e recomeça o intervalo
  ([código-fonte do core](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/helpers/update_coordinator.py)),
  então um fluxo constante de teclas, ou de pushes da TV, adiaria para sempre a
  sondagem de reconciliação. A integração de anjulahettige esbarrou nesse bug.
- **As teclas vão primeiro.** Enquanto teclas do controle remoto estão sendo
  enviadas, as leituras de fundo esperam até 2 s depois da última tecla, e nunca
  mais do que um intervalo de sondagem no total. Junto com as duas prioridades
  do cliente, isso impede que uma sequência de setas fique na fila atrás do
  `getTVStates`.
- Um push do canal de configurações rápidas (M4) atualiza o mesmo `TvState` do
  mesmo jeito. Cada grupo guarda o próprio carimbo de tempo, então uma resposta
  de sondagem mais antiga que um push não o sobrescreve.
- Um único -32002 no `getTVStates` mantém os valores anteriores; só uma
  sequência de cinco vira uma falha (o fork contou seis isolados em 68 horas em
  uma TV).
- `PARALLEL_UPDATES` é definido em todas as plataformas: `0` para as plataformas
  que só leem o coordenador, `1` para as plataformas que enviam comandos
  ([regra `parallel-updates`](https://contributors.home-assistant.io/core/quality-scale/rules/)).

### 10.5 Estado de energia

Sinais, em ordem de confiança, para uma TV que não é Frame:

| Sinal                                   | Precisa de | Custo                       | Diz                                                                      |
| --------------------------------------- | ---------- | --------------------------- | ------------------------------------------------------------------------ |
| `device.PowerState` do REST             | nada       | cerca de 3 ms quando ligada | `on` ou `standby`, quando o modelo informa o campo                       |
| Leitura do `powerControl` do IP Control | token      | 0,1 a 0,3 s                 | `powerOn` ou `powerOff`, também em modo de espera                        |
| Nada responde nas portas 8001 e 1516    | nada       | um timeout curto            | inacessível: modo de espera profundo, fora da tomada ou problema de rede |

Como eles são combinados:

- **Uma mudança que não provocamos é confirmada.** Quando uma sondagem encontra
  a TV ligada depois do modo de espera, ou em modo de espera depois de ligada, e
  nenhum comando nosso explica isso, uma segunda verificação roda um segundo
  depois e pergunta tanto ao REST quanto ao IP Control. "Ligada" só é publicado
  se os dois disserem ligada; "desligada", só se nenhum dos dois disser ligada.
  Uma mudança que nós comandamos não precisa de segunda verificação. Isso custa
  um segundo quando alguém usa o controle remoto da própria TV, e impede que uma
  TV que desperta por um instante durante o modo de espera dispare automações
  ([risco R16](#19-riscos)).
- **Enquanto a TV liga, quem decide é a leitura pelo IP Control.** O REST pode
  levar mais de 15 segundos para voltar a responder depois de um despertar (a
  revisão da pull request 236).
- **Uma verificação que estoura o timeout é ausência de informação.** Sozinha,
  ela nunca transforma "ligada" em "desligada"; duas seguidas levam a
  UNREACHABLE.
- **Depois de um reinício do Home Assistant**, o estado é desconhecido até a
  primeira verificação responder. Nunca se presume que a TV está desligada.

O coordenador transforma esses sinais em um de cinco estados internos:

```text
          powerOn enviado               ligada confirmada
  STANDBY ───────────────► TURNING_ON ───────────────────► ON
     ▲  ▲                      │ 60 s sem "on"              │
     │  └──────────────────────┘                            │ powerOff enviado
     │                                                      ▼
     │    modo de espera confirmado, ou silêncio      TURNING_OFF
     └──────────────────────────────────────────────────────┘
                                             (20 s sem "standby" e ainda "on" ──► ON)

  UNREACHABLE: nada responde. Chega-se a ele de qualquer estado, depois de duas verificações com falha.
```

O que o usuário vê:

- Reprodutor de mídia e controle remoto: `on` para ON e para TURNING_ON depois
  que a TV informa que ligou; `off` para STANDBY, TURNING_OFF e UNREACHABLE. Uma
  TV desligada pode simplesmente não responder, então a integração não consegue
  distinguir "inacessível" de "desligada", e mostrar `off` mantém o `turn_on`
  disponível. A integração do core tem a mesma visão: as entidades dela
  continuam disponíveis enquanto existe um jeito de ligar a TV.
- Todas as entidades de controle (seletores, números, interruptores) ficam
  `unavailable`, a não ser que a TV esteja em ON.
- Um sensor binário de diagnóstico, "Controle IP", mostra se a porta 1516
  responde com o nosso token. Em modo de espera, ele é conferido uma vez por
  minuto. É essa entidade que diz ao Rodrigo, no gráfico de histórico, se a TV
  some da rede durante a noite (risco R1) e se um `turn_on` pode funcionar neste
  momento.
- Tudo fica `unavailable` enquanto o token de IP Control está rejeitado e uma
  reautenticação está pendente.

O log segue a escala de qualidade: uma linha `info` quando a TV para de
responder e uma quando ela volta; uma TV em modo de espera só é registrada em
`debug`. O coordenador levanta `UpdateFailed` só para uma falha de verdade
(cinco recusas seguidas, uma resposta malformada), nunca para o modo de espera.
O `UpdateFailedUnreachable`
([novo na 2026.12](https://contributors.home-assistant.io/blog/2026/11/13/update-failed-unreachable/))
não é usado pelo mesmo motivo: ele deixaria o reprodutor de mídia indisponível
toda noite.

### 10.6 Ligar e desligar

**Ligar** (`media_player.turn_on`, `remote.turn_on`):

1. Se a TV já está sendo ligada (TURNING_ON, iniciado há menos de 30 s), não
   fazer nada.
2. Enviar o `powerControl` do IP Control com `powerOn`, com prioridade de
   usuário. Uma resposta -32002, ou uma conexão que cai durante esta única
   requisição, não é um erro: um aparelho em modo de espera muitas vezes
   responde assim e liga mesmo assim. Qualquer outro erro encerra a sequência.
3. Repetir a verificação de energia a cada segundo. Na Q70C, a TV informa que
   ligou depois de cerca de 6 segundos.
4. Se a TV responde mas ainda informa modo de espera, repetir o mesmo `powerOn`
   em +3 s e +10 s. Ele é idempotente, então repetir é seguro.
5. Quando a TV informa que ligou, aplicar a fonte que tiver sido selecionada
   nesse meio-tempo: enviá-la, ler a entrada de volta e enviá-la de novo
   enquanto a TV informar outra, no máximo três vezes em dez segundos. Enquanto
   inicia, a TV abre o Samsung Home e pode descartar a primeira requisição.
6. Se passarem 60 s, levantar um erro traduzido ("A TV não ligou") e voltar ao
   estado que a verificação informa. Se a porta 1516 não responder de jeito
   nenhum, o erro diz isso e cita as configurações da TV a conferir.

O que a tela mostra depois do `powerOn` é escolha da TV: o Samsung Home em
alguns aparelhos, a última entrada ou o último aplicativo em outros (item V19).
Não enviamos teclas para mudar isso.

Um comando que chega enquanto a TV está sendo ligada espera por ela, por até 30
s. Um comando para uma TV desligada, sem que ela esteja sendo ligada, falha na
hora ([seção 13.2](#132-erros)).

**Desligar** (`turn_off`):

1. Enviar o `powerControl` com `powerOff`. Uma recusa levanta um erro na hora.
2. Ler o estado de energia por até 5 s (o fork mediu cerca de 2,3 s em um
   aparelho de 2023). Três resultados: desligada confirmada; claramente ainda
   ligada, o que levanta um erro; sem resposta ou com uma resposta pouco clara,
   o que conta como **desligada**.
3. Nada mais é enviado. Em particular, nenhuma `KEY_POWER`: o fork descobriu que
   uma tecla de alternância enviada a uma TV que estava entrando em modo de
   espera a ligou de volta em três de quatro tentativas.

**Reiniciar** (M3): `powerControl` com `reboot`; a entrada continua sondando e
se recupera sozinha.

### 10.7 Emparelhamento e tokens

| Credencial                                          | Como é obtida                                                                            | Onde fica    | Perde-se quando                                                                                                                                                          |
| --------------------------------------------------- | ---------------------------------------------------------------------------------------- | ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Token de IP Control                                 | `createAccessToken` e "Allow" na TV, ou um token existente digitado na configuração (M1) | `entry.data` | A TV o esquece; o usuário remove o dispositivo na TV; **outro controlador emparelha** (nas TVs que guardam um token só, V17); o MAC do Home Assistant muda (a verificar) |
| Impressão digital do certificado, uma por porta TLS | lida na primeira conexão da configuração, antes de qualquer token ser enviado            | `entry.data` | A TV apresenta outro certificado: talvez uma atualização de firmware ou uma restauração de fábrica (V21)                                                                 |
| Token do controle remoto                            | primeira conexão na 8002, "Allow" na TV (M2)                                             | `entry.data` | O mesmo, ou o nome do cliente muda                                                                                                                                       |
| Configurações rápidas                               | nenhuma                                                                                  | nada         | não se aplica                                                                                                                                                            |

- Os tokens ficam na entrada de configuração, como em toda integração do Home
  Assistant; o arquivo é o `.storage/core.config_entries`, no disco do usuário.
  Eles são mascarados nos diagnósticos e nunca vão para o log.
- Alguns firmwares devolvem um token novo do controle remoto em uma conexão. A
  entrada é atualizada no lugar. Não há update listener, então isso não
  recarrega nada.
- O nome de cliente do canal do controle remoto é uma constante. A TV prende o
  token a ele.
- O emparelhamento só é iniciado pelo usuário, em um fluxo. A integração nunca
  emparelha de novo por conta própria: duas respostas "Deny" podem bloquear o
  controlador, e cada chamada põe um pop-up na tela.
- **O emparelhamento é tratado como exclusivo.** Até o item V17 mostrar que a
  Q70C guarda vários tokens, presume-se que um novo emparelhamento desconecta o
  que quer que controlasse a TV antes: a integração em uso hoje, um segundo Home
  Assistant, um sistema de controle, o nosso próprio script de captura. O passo
  de emparelhamento diz isso antes de perguntar à TV.
- **Um token existente pode ser usado no lugar.** O passo de emparelhamento tem
  um campo opcional para um token que outro controlador já tem. Ele é conferido
  com uma leitura (`powerControl`, que não mostra pop-up) e guardado como um
  token novo. Dois controladores passam então a compartilhar um token, e nenhum
  desconecta o outro; só um deles deve ficar habilitado por vez, porque a TV
  aceita uma conexão por vez. É isso que torna os testes e a migração
  reversíveis ([seção 18.7](#187-migração-a-partir-do-fork),
  [Q17](#20-perguntas-em-aberto-para-o-rodrigo)).

### 10.8 Capacidades

O que uma TV suporta é aprendido, por TV e por método, como um de três valores:
desconhecido, suportado, não suportado.

- "Suportado" é registrado quando a TV responde a uma leitura com sucesso.
- "Não suportado" só é registrado no -32001 ("Not supported model").
- -32601, -32000, -32002 e -32003 deixam o valor como desconhecido: dependem do
  estado da TV. (O fork chegou a desligar o volume absoluto por seis horas por
  causa de um único -32601 durante o Modo Ambiente.)
- O mapa é guardado junto com a versão de firmware em que foi aprendido, e
  apagado quando o `getDeviceInformation` informa um firmware diferente ou
  quando a TV é emparelhada de novo.
- As entidades opcionais (as configurações avançadas) são criadas na primeira
  vez em que o método delas é registrado como suportado, e daí em diante ficam
  no registro de entidades. Nenhuma entidade é criada para algo que esta TV
  nunca respondeu: a Q70C não vai ganhar uma entidade "brilho de pico"
  indisponível para sempre.

### 10.9 Onde fica cada tipo de dado

| Dado                                                                                          | Onde                         | Quem altera                                                                                         | Recarrega a entrada |
| --------------------------------------------------------------------------------------------- | ---------------------------- | --------------------------------------------------------------------------------------------------- | ------------------- |
| Host, UUID do dispositivo (ID único), MAC, tokens, impressões digitais de certificado, portas | `entry.data`                 | fluxos de configuração, de reautenticação e de reconfiguração; um token do controle remoto renovado | só pelos fluxos     |
| Escolhas do usuário (quais aplicativos e entradas mostrar)                                    | `entry.options`              | fluxo de opções (`OptionsFlowWithReload`)                                                           | sim                 |
| Mapa de capacidades, lista de aplicativos, lista de entradas, ícones dos aplicativos          | `Store` (`smart_tv.<entry>`) | o runtime                                                                                           | não                 |
| Estado ao vivo                                                                                | dados do coordenador         | sondagens e pushes                                                                                  | não                 |

Não há update listener. O Home Assistant transformou em erro, na 2026.12, a
combinação de um update listener com recargas feitas por um fluxo
([post do blog](https://contributors.home-assistant.io/blog/2026/05/07/config-entry-listener-together-with-reloading-methods/)),
e o histórico do fork mostra por que isso é frágil: salvar uma porta ou um token
aprendido recarregava a entrada, o que reabria a conexão do controle remoto, o
que fazia algumas TVs mostrarem de novo o pop-up de emparelhamento. O `Store` é
removido em `async_remove_entry`.

### 10.10 Acompanhando as mudanças da plataforma em 2026

A primeira versão é escrita para o Home Assistant 2026.12 e usa as formas atuais
desde o início:

- O `DeviceInfo` é montado em uma única chamada do construtor; ele virou uma
  dataclass, e definir chaves depois está obsoleto
  ([post do blog](https://contributors.home-assistant.io/blog/2026/10/13/device-info-class/)).
- Todo resultado de fluxo passa `step_id`
  ([post do blog](https://contributors.home-assistant.io/blog/2026/10/23/flow-results-require-step-id/)).
- `reauth_successful` e `reconfigure_successful` são strings centrais; não as
  redefinimos
  ([post do blog](https://contributors.home-assistant.io/blog/2026/09/28/central-config-flow-abort-reasons/)).
- Os esquemas são escritos com o Probatio, que substituiu o voluptuous na 2026.9
  ([post do blog](https://contributors.home-assistant.io/blog/2026/09/30/probatio-validation-engine/)).
- Os problemas de reparo são vinculados à entrada de configuração deles
  ([post do blog](https://contributors.home-assistant.io/blog/2026/10/28/issue-registry-refresh/)).
- As constantes de plataforma vêm dos novos enums
  ([post do blog](https://contributors.home-assistant.io/blog/2026/12/18/platform-constants/)).
- As entidades implementam `async_entity_id_changed` onde assinam alguma coisa,
  para participar das mudanças de ID de entidade feitas no lugar
  ([post do blog](https://contributors.home-assistant.io/blog/2026/10/12/new-entity-lifecycle-hooks/)).

As descontinuações que afetam integrações personalizadas valem por doze meses e
são anunciadas nesse blog; a atualização mensal do Home Assistant feita pelo
Renovate, mais uma execução noturna do CI, é como ficamos sabendo delas.

## 11. Fluxo de configuração, opções, reconfiguração, reautenticação, descoberta

Escrito conforme a documentação de
[fluxo de configuração](https://contributors.home-assistant.io/core/integrations/config-flow/),
de
[reautenticação e reconfiguração](https://contributors.home-assistant.io/core/integrations/reauth-reconfigure/)
e de
[fluxo de opções](https://contributors.home-assistant.io/core/integrations/options-flow/).

### 11.1 Configuração inicial (M1)

```text
user ──► (verificação REST) ──► ip_control ──► (leitura do certificado; emparelhamento, até 30 s, ou conferência do token) ──► entrada criada
                 │                   │
                 │                   └─ erros: tv_is_off, prompt_not_accepted, ip_remote_disabled, no_free_token, token_rejected
                 └─ interrupções: cannot_connect, not_supported, already_configured (endereço atualizado)
```

1. **`user`**: um campo, o endereço da TV (IP ou nome de host), e um nome
   opcional. Nome padrão: como a TV chama a si mesma (`device.name`, "TV" no
   caso da TV do Rodrigo).
2. **Verificação REST** (sem um passo próprio): ler `/api/v2/` até três vezes.
   Conferências: é uma TV Samsung com Tizen; o ID único é definido a partir do
   UUID do dispositivo e `_abort_if_unique_id_configured(updates={host})` roda,
   de modo que adicionar uma TV já configurada só atualiza o endereço dela. Se a
   TV informa modo de espera, o passo seguinte diz "ligue a TV primeiro".
3. **`ip_control`**: explica, no idioma do usuário, as duas configurações da TV
   (IP Remote, Power On with Mobile) com o caminho no menu, que a TV precisa
   estar ligada e mostrando uma entrada ou um canal (não o Samsung Home), e que
   a resposta na TV precisa ser "Allow". Também diz o que o emparelhamento pode
   custar: em algumas TVs, ele desconecta qualquer outro controlador emparelhado
   antes. Se outra integração está configurada para a mesma TV, o passo diz
   qual. Uma seção recolhida oferece a alternativa: um campo para um token de
   acesso existente. Ao enviar, o fluxo primeiro lê e guarda a impressão digital
   do certificado. Com um token digitado, ele confere o token com uma leitura e
   não mostra nenhum pop-up na TV; um token rejeitado é o erro `token_rejected`.
   Caso contrário, ele envia `createAccessToken` e mostra um passo de progresso
   enquanto espera. Resultados:
   - Token recebido: ler `getDeviceInformation` (modelo, firmware, número de
     série), criar a entrada.
   - A porta recusa a conexão: erro `ip_remote_disabled`, com o caminho no menu
     de novo e a observação de que alguns modelos não têm IP Control.
   - 30 s sem resposta: erro `prompt_not_accepted`; o usuário pode tentar de
     novo. O texto do passo avisa que negar duas vezes pode bloquear o Home
     Assistant na TV.
   - -32011: erro `no_free_token`, com instruções para remover um dispositivo
     antigo na lista de dispositivos da TV.
4. A regra Bronze `test-before-configure` é atendida pela verificação e pelo
   emparelhamento: uma entrada só é criada para uma TV que respondeu aos dois.

A partir do M2, o fluxo ganha um segundo passo de emparelhamento, opcional, para
o canal do controle remoto, e a configuração sem IP Control passa a ser possível
para as TVs que não o têm (só controle remoto e estado, sem ligar a TV até o
Wake-on-LAN existir).

### 11.2 Opções (M2)

O M1 não tem opções, então não tem fluxo de opções. A partir do M2:

- **Aplicativos mostrados como fontes**: uma seleção múltipla preenchida com a
  lista de aplicativos descobertos.
- **Entradas mostradas como fontes** (M4): uma seleção múltipla das entradas da
  TV.

As duas são seletores tipados. Não há dicionários em texto livre, nem intervalo
de sondagem, nem escolha de transporte. O fluxo é um `OptionsFlowWithReload`.

### 11.3 Reconfiguração (M1, ampliada no M2)

`async_step_reconfigure` oferece um menu:

- **Mudar o endereço.** Verifica o novo endereço, interrompe o fluxo com
  `unique_id_mismatch` se for outra TV, e depois chama
  `async_update_reload_and_abort`.
- **Emparelhar o IP Control de novo** e, a partir do M2, **emparelhar o controle
  remoto de novo**: os mesmos passos de emparelhamento da configuração inicial,
  incluindo a leitura do certificado e o campo para um token existente.

O Home Assistant não inicia uma reautenticação enquanto um fluxo de
reconfiguração está aberto (a integração de anjulahettige documenta isso), então
um token que se revela rejeitado durante uma reconfiguração é tratado dentro
desse fluxo, indo para o passo de emparelhamento.

### 11.4 Reautenticação (M1)

Um token rejeitado (-32010, ou -32700 com um token; a partir do M2,
`ms.channel.unauthorized`) não derruba a entrada inteira. O cliente afetado para
de enviar, o runtime chama `entry.async_start_reauth`, e o passo
`reauth_confirm` diz qual credencial foi rejeitada e executa o passo de
emparelhamento correspondente. O estado que ainda pode ser lido (o estado de
energia pelo REST) continua sendo atualizado. Em caso de sucesso, a entrada é
recarregada com o novo token.

Um certificado que não bate mais com a impressão digital guardada é tratado do
mesmo jeito, com um passo próprio. O `certificate_changed` mostra o começo e o
fim da impressão digital antiga e da nova, diz o que costuma causar uma mudança
(uma atualização de firmware, uma restauração de fábrica ou outro aparelho neste
endereço) e pede a confirmação do usuário. Depois disso, o token guardado é
testado; se a TV o rejeitar, vem o passo de emparelhamento.

### 11.5 Descoberta (M5)

- Matchers no manifesto como os da integração do core: SSDP
  (`urn:samsung.com:device:RemoteControlReceiver:1`, `MainTVAgent2`), zeroconf
  (`_airplay._tcp.local.` com uma propriedade de fabricante Samsung), DHCP com
  `registered_devices`, para que um endereço que mudou atualize a entrada
  ([descoberta de rede](https://contributors.home-assistant.io/core/integrations/network-discovery/)).
- Todo passo de descoberta lê `/api/v2/`, define o ID único, atualiza o endereço
  de uma entrada existente e, se não houver uma, pede confirmação antes de ir
  para o passo de emparelhamento.
- O mesmo listener de SSDP avisa o runtime quando a TV se anuncia ("alive"). O
  coordenador então faz a verificação na hora, em vez de esperar a próxima
  sondagem, como faz o LocalThings. O anúncio é uma pista e nunca um estado:
  quem decide é a verificação.
- Duas coisas a conferir quando chegarmos lá (V14): se a TV também anuncia um
  dispositivo SSDP para o servidor de IP Control dela, o que diria ao fluxo que
  o IP Remote está habilitado; e como a descoberta se comporta para uma
  integração instalada pelo Marketplace, já que o anúncio do Marketplace diz que
  a descoberta é uma das coisas que as integrações do core continuam recebendo.
  De qualquer forma, o usuário também vai ver a descoberta "Samsung Smart TV" do
  core para a mesma TV, que pode ser ignorada.

### 11.6 Falhas na configuração

`async_setup_entry` levanta `ConfigEntryNotReady` quando a identidade da TV não
pode ser confirmada, com uma mensagem traduzida
([falhas na configuração](https://contributors.home-assistant.io/core/integrations/setup-failures/)).
Uma TV em modo de espera não é uma falha: o REST responde em modo de espera na
Q70C, e, para uma TV que não responde nada, a entrada mesmo assim carrega a
partir da identidade guardada e mostra `off`. Do contrário, um reinício do Home
Assistant à noite deixaria a TV sem um `turn_on`.

## 12. Entidades e nomes

### 12.1 Regras

Da
[documentação de nomes de entidades](https://contributors.home-assistant.io/core/entities/naming/):

- `has_entity_name = True` em todas as entidades.
- O recurso principal do dispositivo não tem nome próprio (`name = None`) e
  recebe o nome do dispositivo. É o caso do reprodutor de mídia e do controle
  remoto.
- Todas as outras entidades recebem o nome por uma `translation_key`, ou ficam
  com o nome da classe de dispositivo quando esse é o nome certo (o botão de
  reiniciar).
- Os nomes usam maiúscula só na primeira palavra: "Modo de imagem", não "Modo de
  Imagem".
- O transporte nunca aparece em um nome. Existe um "Modo de imagem", não um
  "Modo de imagem (IP Control)".
- Os IDs únicos são `<device UUID>_<key>` e nunca mudam depois de lançados.
- Categorias de entidade: `config` para as configurações, `diagnostic` para o
  sensor de conectividade. As entidades menos comuns ficam desabilitadas por
  padrão.

### 12.2 A convenção do Rodrigo e como o Home Assistant 2026.12 monta os IDs de entidade

A convenção: nomes de entidade relativos ao dispositivo, e o ID da entidade é o
slug de `<device> <entity>`.

O Home Assistant monta o ID da entidade uma única vez, quando a entidade é
registrada pela primeira vez, a partir de partes do nome. Conferido no
código-fonte da 2026.12.3 (`homeassistant/helpers/entity_registry.py`) e
afirmado na documentação de nomes:

- As partes padrão são a área, o dispositivo pai, o dispositivo e o nome da
  entidade. Quais partes são usadas é uma configuração de cada instalação
  (`entity_id_parts`, nas configurações do registro de entidades), não algo que
  uma integração controla.
- Os nomes vêm das traduções em inglês, a não ser que o idioma do servidor seja
  um dos que recebem IDs de entidade no próprio idioma. O `pt-BR` é um deles,
  então no servidor do Rodrigo os IDs vêm dos nomes em português.
- "Never rely on a specific entity ID in your integration" (documentação de
  nomes). Não dependemos.

O que isso dá no servidor do Rodrigo, para um dispositivo chamado "TV" e sem
área no momento em que as entidades são criadas pela primeira vez:

| Entidade                    | ID da entidade                 |
| --------------------------- | ------------------------------ |
| Reprodutor de mídia         | `media_player.tv`              |
| Controle remoto             | `remote.tv`                    |
| Modo de imagem              | `select.tv_modo_de_imagem`     |
| Luz de fundo                | `number.tv_luz_de_fundo`       |
| Reiniciar                   | `button.tv_reiniciar`          |
| Controle IP (conectividade) | `binary_sensor.tv_controle_ip` |

Dois cuidados, ambos no checklist manual:

- Se o dispositivo já tem uma área quando uma entidade é criada pela primeira
  vez, e a instalação ainda usa as partes padrão, o ID ganha a área na frente
  (`media_player.sala_tv`). As entidades acrescentadas por uma release posterior
  (os seletores do M3, por exemplo) são criadas depois que o dispositivo já tem
  uma área. Ou a instalação do Rodrigo já tem `entity_id_parts` definido como
  dispositivo e entidade, ou os IDs precisam de uma conferida depois de cada
  atualização que acrescenta entidades
  ([Q9](#20-perguntas-em-aberto-para-o-rodrigo)).
- Enquanto o fork ainda está instalado, ele é o dono de `media_player.tv` e
  `remote.tv`, e as nossas seriam criadas como `media_player.tv_2`. A ordem da
  migração está na [seção 18.7](#187-migração-a-partir-do-fork).

### 12.3 Lista de entidades

Nomes nos dois idiomas. O português segue os menus da própria TV.

| Chave                     | Plataforma      | Nome em inglês          | Nome em português (pt-BR)       | Padrão       | Categoria  | A partir de | Observações                                                                |
| ------------------------- | --------------- | ----------------------- | ------------------------------- | ------------ | ---------- | ----------- | -------------------------------------------------------------------------- |
| (principal)               | `media_player`  | (nome do dispositivo)   | (nome do dispositivo)           | habilitada   |            | M1          | Classe de dispositivo `tv`.                                                |
| (principal)               | `remote`        | (nome do dispositivo)   | (nome do dispositivo)           | habilitada   |            | M1          |                                                                            |
| `ip_control`              | `binary_sensor` | IP Control              | Controle IP                     | habilitada   | diagnostic | M1          | Classe de dispositivo `connectivity`.                                      |
| `picture_mode`            | `select`        | Picture mode            | Modo de imagem                  | habilitada   | config     | M3          | Opções traduzidas: Dynamic / Dinâmico, Movie / Filme, e assim por diante.  |
| `backlight`               | `number`        | Backlight               | Luz de fundo                    | habilitada   | config     | M3          | 0 a 50.                                                                    |
| `contrast`                | `number`        | Contrast                | Contraste                       | desabilitada | config     | M3          |                                                                            |
| `brightness`              | `number`        | Brightness              | Brilho                          | desabilitada | config     | M3          |                                                                            |
| `sharpness`               | `number`        | Sharpness               | Nitidez                         | desabilitada | config     | M3          |                                                                            |
| `color`                   | `number`        | Color                   | Cor                             | desabilitada | config     | M3          |                                                                            |
| `tint`                    | `number`        | Tint                    | Matiz                           | desabilitada | config     | M3          |                                                                            |
| `color_tone`              | `select`        | Color tone              | Tom de cor                      | desabilitada | config     | M3          |                                                                            |
| `sound_output`            | `select`        | Sound output            | Saída de som                    | habilitada   | config     | M3          | Alto-falante da TV ou externo.                                             |
| `picture_clarity`         | `select`        | Picture clarity         | Clareza de imagem               | desabilitada | config     | M3          | O nome que o menu da Samsung dá ao Auto Motion Plus. Só se a TV responder. |
| `contrast_enhancer`       | `select`        | Contrast enhancer       | Otimizador de contraste         | desabilitada | config     | M3          | Só se a TV responder.                                                      |
| `apply_picture_settings`  | `select`        | Apply picture settings  | Aplicar configurações de imagem | desabilitada | config     | M3          | Só se a TV responder.                                                      |
| `peak_brightness`         | `select`        | Peak brightness         | Brilho de pico                  | desabilitada | config     | M3          | Não esperado na Q70C.                                                      |
| `hdr_tone_mapping`        | `select`        | HDR tone mapping        | Mapeamento de tons HDR          | desabilitada | config     | M3          | Não esperado na Q70C.                                                      |
| `auto_hdr_remastering`    | `switch`        | Auto HDR remastering    | Remasterização HDR automática   | desabilitada | config     | M3          | Não esperado na Q70C.                                                      |
| `brightness_optimization` | `switch`        | Brightness optimization | Otimização de brilho            | desabilitada | config     | M3          | Só se a TV responder.                                                      |
| `motion_lighting`         | `switch`        | Motion lighting         | Iluminação por movimento        | desabilitada | config     | M3          | Só se a TV responder.                                                      |
| `auto_power_saving`       | `switch`        | Auto power saving       | Economia de energia automática  | desabilitada | config     | M3          | Só se a TV responder.                                                      |
| `energy_saving`           | `switch`        | Energy saving solution  | Solução de economia de energia  | desabilitada | config     | M3          | Só se a TV responder.                                                      |
| (classe de dispositivo)   | `button`        | Restart                 | Reiniciar                       | habilitada   | config     | M3          | Classe de dispositivo `restart`; o nome vem da classe.                     |
| `game_mode`               | `select`        | Game mode               | Modo Jogo                       | habilitada   | config     | M4          | Configurações rápidas.                                                     |

De propósito, **não** são entidades: o modo de som (é o `sound_mode` do
reprodutor de mídia), a fonte (o `source` do reprodutor de mídia), um
interruptor de energia, sensores que repetem o volume, o mudo, a entrada ou o
modo de imagem do reprodutor de mídia.

### 12.4 O reprodutor de mídia

| Recurso                                                 | A partir de | Como                                                                                                                                                                                                                                                                                                              |
| ------------------------------------------------------- | ----------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `TURN_ON`, `TURN_OFF`                                   | M1          | [Seção 10.6](#106-ligar-e-desligar).                                                                                                                                                                                                                                                                              |
| `VOLUME_SET`, `VOLUME_STEP`, `VOLUME_MUTE`              | M1          | IP Control. O `VOLUME_SET` é removido enquanto a saída de som atual recusa volume absoluto, ou informa o volume travado em 0.                                                                                                                                                                                     |
| `SELECT_SOURCE`                                         | M1          | Entradas no M1 (TV, HDMI 1 a 4), aplicativos a partir do M2, os nomes que a própria TV dá às entradas a partir do M4. No M1, a fonte é a entrada que a TV informa, que continua sendo a entrada HDMI que está por baixo enquanto um aplicativo está na tela; o aplicativo em execução a substitui a partir do M2. |
| `PLAY`, `PAUSE`, `STOP`, `NEXT_TRACK`, `PREVIOUS_TRACK` | M2          | Teclas do controle remoto. O estado continua `on`: a TV não informa estado de reprodução.                                                                                                                                                                                                                         |
| `PLAY_MEDIA`                                            | M2          | `media_content_type: app`.                                                                                                                                                                                                                                                                                        |
| `SELECT_SOUND_MODE`                                     | M3, M4      | IP Control onde for suportado, configurações rápidas no restante.                                                                                                                                                                                                                                                 |
| Nome e ícone do aplicativo                              | M2, M4      | `app_name` a partir do M2; o ícone pelo proxy de imagens de mídia a partir do M4.                                                                                                                                                                                                                                 |

Estado: `on` ou `off`. O `MediaPlayerState.STANDBY` está obsoleto
([entidade de reprodutor de mídia](https://contributors.home-assistant.io/core/entities/media-player/)),
e não inventamos nenhum `playing`.

### 12.5 O controle remoto

- `turn_on` e `turn_off`: as mesmas sequências do reprodutor de mídia.
- `send_command`: uma lista de comandos com `num_repeats`, `delay_secs` e
  `hold_secs`
  ([entidade de controle remoto](https://contributors.home-assistant.io/core/entities/remote/)).
- Nomes dos comandos: os códigos `KEY_*` que os usuários conhecem da
  documentação do core. No M1, as teclas que o IP Control consegue enviar são
  aceitas pelos dois nomes (`KEY_ENTER` e `enter`); uma tecla desconhecida ou
  não suportada levanta um `ServiceValidationError` traduzido que lista o que é
  suportado. A partir do M2, todo código `KEY_*` vai pelo canal do controle
  remoto, e o `hold_secs` funciona.

### 12.6 Traduções

- As integrações personalizadas entregam arquivos prontos em `translations/`;
  não há `strings.json` nem Lokalise, e as referências `[%key:...%]` não
  funcionam, então toda string é escrita por extenso
  ([guia de integrações do Marketplace](https://contributors.home-assistant.io/marketplace/guides/integrations/)).
- `en.json` e `pt-BR.json` estão os dois completos em toda pull request que
  acrescenta uma string. Um teste compara os conjuntos de chaves e os
  placeholders dos dois, e confere que toda `translation_key` usada por uma
  entidade tem um nome.
- Seções usadas: `config`, `options`, `entity`, `exceptions`, `issues`,
  `services`, `selector`.
- O texto em português é revisado pelo Rodrigo, comparando com os menus da TV,
  na primeira pull request que acrescenta cada termo.

## 13. Ações (serviços)

### 13.1 Só ações padrão, até o M5

O fork registra 31 ações próprias (4 gerais, 27 para a arte da Frame). Nós não
registramos **nenhuma** do M1 ao M5. Tudo de que a TV do Rodrigo precisa é uma
ação padrão de entidade, que é também o que assistentes de voz, dashboards e
blueprints já entendem:

| Ação                                                                                                                           | Entidade            | A partir de |
| ------------------------------------------------------------------------------------------------------------------------------ | ------------------- | ----------- |
| `media_player.turn_on`, `turn_off`, `toggle`                                                                                   | reprodutor de mídia | M1          |
| `media_player.volume_set`, `volume_up`, `volume_down`, `volume_mute`                                                           | reprodutor de mídia | M1          |
| `media_player.select_source`                                                                                                   | reprodutor de mídia | M1          |
| `remote.turn_on`, `turn_off`, `send_command`                                                                                   | controle remoto     | M1          |
| `media_player.play_media` (aplicativos), `media_play`, `media_pause`, `media_stop`, `media_next_track`, `media_previous_track` | reprodutor de mídia | M2          |
| `media_player.select_sound_mode`                                                                                               | reprodutor de mídia | M3, M4      |
| `select.select_option`, `number.set_value`, `switch.turn_on`, `switch.turn_off`, `button.press`                                | configurações       | M3, M4      |

### 13.2 Erros

Da
[documentação de ações](https://contributors.home-assistant.io/core/integrations/actions/):
"Errors are always exceptions, never error codes in the response."

- `ServiceValidationError` para o que quem chamou errou: uma tecla desconhecida,
  uma fonte que não existe, um valor fora da faixa.
- `HomeAssistantError` para o que a TV recusou ou não fez: a TV está desligada,
  a TV recusou a configuração no modo de imagem atual, a TV não ligou, a TV está
  esperando um OK na tela.
- Toda mensagem tem uma `translation_key` na seção `exceptions`, nos dois
  idiomas, com placeholders para os nomes envolvidos. Nenhuma mensagem é montada
  em Python.
- Um comando para uma TV desligada falha na hora com "A TV está desligada",
  menos o `turn_on` e o `select_source`, que liga a TV primeiro. Nada é enviado
  à TV nesse caso: em modo de espera, ela responde "ok" a um volume absoluto e
  não o aplica, e informar sucesso seria errado. Já enquanto a TV está sendo
  ligada, o comando espera por ela, por até 30 s.

### 13.3 Ações personalizadas, depois

Candidatas, cada uma só quando alguém precisar:

- `smart_tv.send_text`: digitar texto em um campo de texto do Tizen que esteja
  em foco.
- `smart_tv.open_url`: abrir o navegador da TV em uma URL (IP Control).

Regras para quando elas vierem: registradas em `async_setup`, a partir de
`services.py` (regra Bronze `action-setup`); direcionadas à entidade, por
`service.async_register_platform_entity_service`, nunca por um campo de dados
`entity_id`; nomes e descrições só nos arquivos de tradução; descritas no
README.

## 14. Diagnósticos e reparos

### 14.1 Diagnósticos (M1)

`async_get_config_entry_diagnostics`
([documentação de diagnósticos](https://contributors.home-assistant.io/core/integrations/diagnostics/))
devolve:

- A entrada de configuração (dados e opções) e a versão da integração.
- A última resposta do REST em `/api/v2/`.
- As últimas respostas de `getDeviceInformation`, de `getTVStates` e, quando
  lido, de `getVideoStates`.
- O mapa de capacidades: por método do IP Control, o valor registrado, o último
  código de erro e quando ele foi visto.
- Por canal (REST, IP Control, depois controle remoto e configurações rápidas):
  porta, estado, quando respondeu pela última vez, o último erro pelo nome do
  tipo, contadores de requisições, de leituras fundidas, de timeouts e de
  aberturas do circuit breaker.
- O estado atual da máquina de estados de energia e as últimas dez transições
  dela, com os horários, cada uma marcada como comandada, confirmada por uma
  segunda verificação ou encerrada por timeout.
- Outras integrações configuradas para a mesma TV: para cada entrada de
  configuração de outro domínio que aponta para o mesmo endereço, MAC ou
  identificador de dispositivo, o domínio e se ela está habilitada. Nada mais
  sobre elas. (Ideia do SamStream; transforma "quem mais está falando com esta
  TV?" de um palpite em uma linha no arquivo.)
- Se o certificado bate com a impressão digital guardada. A impressão digital em
  si é mascarada.

O mascaramento é feito por `async_redact_data`, com uma única lista que cobre os
tokens, as impressões digitais de certificado, o UUID do dispositivo nas três
grafias (`id`, `duid`, `udn`), os endereços MAC, o número de série, o endereço
do host e o endereço de desenvolvedor que a resposta REST contém. Um teste de
snapshot gera os diagnósticos de uma TV falsa, e um segundo teste garante que
nenhum dos valores secretos da TV falsa aparece em lugar nenhum da saída. Esse
segundo teste existe porque o fork publicou uma versão cujos diagnósticos
continham o token de IP Control em texto puro. O Home Assistant 2027.1
acrescenta `ISSUE_KEYS_TO_REDACT` para relatos de issue pré-preenchidos
([post do blog](https://contributors.home-assistant.io/blog/2026/12/04/diagnostics-issues-to-redact/));
adotamos isso quando a nossa versão mínima chegar lá.

### 14.2 Reparos (M5)

Os problemas são criados com o ID da entrada de configuração, então somem junto
com a entrada, e são removidos assim que a condição deixa de existir
([documentação de reparos](https://contributors.home-assistant.io/core/integrations/repairs/)).

| Problema             | Criado quando                                                                                                                                  | Corrigível | O texto diz ao usuário                                                                                                                  |
| -------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------- | ---------- | --------------------------------------------------------------------------------------------------------------------------------------- |
| `ip_remote_disabled` | A TV está ligada (o REST diz isso) e a porta 1516 recusa conexões há dez minutos                                                               | não        | Onde habilitar IP Remote e Power On with Mobile.                                                                                        |
| `sleeps_too_deep`    | Três vezes seguidas, a TV parou de responder na 1516 em menos de uma hora depois de entrar em modo de espera (só se o risco R1 se confirmar)   | não        | Que o Home Assistant não consegue ligar esta TV a partir do modo de espera profundo, e o que foi tentado.                               |
| `pairing_contested`  | O token foi rejeitado de novo em menos de um dia depois de um emparelhamento bem-sucedido, e outra integração está configurada para a mesma TV | não        | Qual é a integração, que esta TV guarda um único emparelhamento, e as duas saídas: desabilitar uma delas, ou dar o mesmo token às duas. |
| `unknown_capability` | A TV informou um valor ou uma configuração para o qual a integração não tem nome                                                               | não        | Que nada está quebrado, e como enviar o arquivo de diagnósticos para que o valor possa ser acrescentado.                                |

Um token rejeitado não é um problema de reparo; é uma reautenticação, e um
certificado que mudou também. Uma notificação persistente nunca é usada.

## 15. Estratégia de testes

### 15.1 Ferramentas

- **`pytest-homeassistant`**, o pacote de testes oficial, na mesma versão do
  Home Assistant (2026.12.3). O briefing cita o
  `pytest-homeassistant-custom-component`; o
  [guia de testes do Marketplace](https://contributors.home-assistant.io/marketplace/guides/testing/)
  agora documenta o pacote oficial, diz para não instalar os dois, e o
  precedente da Kanso Labs já o usa. A última release do pacote da comunidade é
  a 0.13.375, de 2026-10-25, e ela fixa o Home Assistant 2026.10
  ([Q6](#20-perguntas-em-aberto-para-o-rodrigo)).
- Ele traz `pytest`, `pytest-asyncio`, snapshots do `syrupy`, `freezegun` e as
  fixtures `hass`. Nós acrescentamos o `pytest-cov`.

### 15.2 A TV falsa

Um único modelo roteirizado de TV, `tests/fakes/fake_tv.py`, usado por todos os
testes:

- Estado: energia (ligada, em modo de espera, inacessível), volume, mudo,
  entrada, modo de imagem, saída de som, aplicativos instalados, o conjunto de
  métodos de IP Control suportados, os tokens que ela aceita.
- Chaves de comportamento para as manias da seção 9: responder -32002 uma vez;
  ficar em silêncio por N segundos; chegar ao modo de espera 2,3 s depois do
  `powerOff`; informar modo de espera por 6 s depois do `powerOn`; rejeitar o
  token com -32010 ou com um "Parse error" puro; recusar volume absoluto
  enquanto a saída é externa; **reprovar o teste se duas requisições de IP
  Control se sobrepuserem**, que é como a regra de uma requisição por vez do
  cliente é garantida.
- Chaves para o que o levantamento das outras integrações relatou
  ([seção 6.3](#63-fatos-que-mais-de-um-projeto-relata)): guardar um único
  token, de modo que um segundo `createAccessToken` invalide o primeiro;
  responder ao `powerOn` com -32002, ou derrubar essa conexão, e ligar mesmo
  assim; devolver o `id` como string; responder HTTP 400 quando falta um
  cabeçalho JSON; informar volume, mudo e alto-falante alterados em modo de
  espera, e responder "ok" a um ajuste de volume feito ali sem aplicá-lo;
  informar "ligada" pelo REST por alguns segundos em modo de espera, enquanto o
  IP Control informa desligada; continuar informando a entrada HDMI enquanto um
  aplicativo está na tela.
- Adaptadores a conectam à fronteira do transporte sem sockets reais: as
  requisições HTTP e HTTPS passam pelo `aioclient_mock` do pacote, e os
  WebSockets, por uma conexão falsa roteirizada injetada no cliente. Assim os
  testes rodam com a rede desabilitada, como o plugin de testes do Home
  Assistant exige.
- O tempo é conduzido com a fixture `freezer` e com `async_fire_time_changed`.
  Nenhum teste dorme.
- A fixação do certificado não pode ser testada com uma sessão simulada, porque
  a conferência acontece dentro do connector do aiohttp. Por isso, um módulo dos
  testes de `samsung/` roda o cliente contra um servidor TLS no endereço de
  loopback, com um certificado gerado na hora do teste, e garante que um
  certificado errado interrompe a requisição antes de o token ser escrito. Todos
  os outros testes garantem apenas que a impressão digital guardada é passada em
  cada requisição.

### 15.3 Fixtures a partir de capturas

- `scripts/capture.py` é uma ferramenta nossa, escrita a partir do documento de
  protocolo. No modo só de leitura, ele guarda a resposta REST e todas as
  leituras do IP Control; no modo supervisionado, também executa os testes de
  escrita da lista de verificações, um por vez, cada um confirmado no teclado.
- Ele só emparelha quando iniciado com uma opção explícita. Do contrário, pega
  um token de um arquivo fora do repositório ou de uma variável de ambiente, de
  modo que pode usar o token que a integração em uso já tem (item V17).
- Ele tem uma captura de energia guiada, nos moldes da do SamStream: pede que a
  TV seja desligada e ligada e registra, uma vez por segundo e sem enviar nenhum
  comando, a resposta REST, quais portas respondem e, com um token, a leitura de
  energia do IP Control. Deixado rodando durante a noite, ele é a medição dos
  itens V1 e V22.
- Ele registra a impressão digital do certificado de cada porta TLS em um
  arquivo de estado local e grava na captura apenas se ela mudou desde a última
  execução (item V21).
- Ele sanitiza na origem: UUID, MAC, número de série, token e endereços são
  substituídos por valores falsos fixos antes de qualquer coisa ser gravada em
  disco.
- A saída vai para `tests/fixtures/q70c/` em JSON, um arquivo por resposta, com
  a data da captura, o estado da TV (tela inicial, HDMI, aplicativo, HDR, modo
  de espera) e a versão do firmware dentro do arquivo.
- A TV falsa é carregada a partir desses arquivos, então os testes rodam contra
  o que a TV real disse.
- Para modelos que não temos: fixtures pequenas, escritas à mão, para fatos
  documentados isolados, com a fonte citada no teste. Nunca os arquivos do fork.

### 15.4 O que é testado

| Camada                         | Testes                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Clientes de `samsung/`         | Formatos e cabeçalhos das requisições; todos os códigos de erro e os dois formatos de erro; a conferência do `id` e o limite de tamanho; a fila (prioridade, sem sobreposição, leituras fundidas, nenhuma escrita fundida); os tempos do circuit breaker; timeouts; a impressão digital em toda requisição, e nenhum token escrito para um certificado errado; o token nunca em logs nem em erros.                                      |
| Energia                        | Todas as transições da máquina de estados; ligar com respostas tardias de modo de espera e com repetições, e com -32002 ou uma conexão derrubada como resposta; a proteção contra repetição; uma fonte escolhida enquanto a TV liga; a segunda verificação para uma mudança que não provocamos, incluindo um falso "ligado" em modo de espera; desligar com cada um dos três resultados; nenhum comando enviado no caso "desconhecido". |
| Coordenador                    | Valores pendentes confirmados, corrigidos e expirados; uma única leitura de confirmação para uma rajada de comandos; um teste que envia teclas por mais tempo do que um intervalo de sondagem e garante que a sondagem rodou mesmo assim; o mesmo com pushes; leituras seguradas durante as teclas, e nunca por mais de um intervalo.                                                                                                   |
| Fluxo de configuração          | Todos os passos, erros e interrupções, a 100% (regra Bronze `config-flow-test-coverage`): já configurada com um endereço novo, TV desligada, pop-up não aceito, porta recusada, nenhum token livre, um token existente aceito e rejeitado, outra integração citada, reautenticação, um certificado que mudou, reconfiguração.                                                                                                           |
| Carregamento e descarregamento | A entrada carrega com a TV ligada, em modo de espera e inacessível; o descarregamento fecha todas as conexões e tarefas; a remoção apaga o `Store`.                                                                                                                                                                                                                                                                                     |
| Entidades                      | Snapshot dos estados e das entradas de registro por plataforma (`snapshot_platform`); cada ação contra a TV falsa, incluindo as recusas; regras de disponibilidade; comandos recusados enquanto a TV está desligada, sem nada enviado; comandos que esperam a TV ligar.                                                                                                                                                                 |
| Diagnósticos                   | Snapshot, e a garantia de que não há segredos.                                                                                                                                                                                                                                                                                                                                                                                          |
| Traduções                      | `en.json` e `pt-BR.json` têm as mesmas chaves e placeholders; toda `translation_key` usada no código existe; toda chave de exceção existe.                                                                                                                                                                                                                                                                                              |
| Capacidades e armazenamento    | As regras dos três estados; reinício do mapa na mudança de firmware; migrações do `Store`.                                                                                                                                                                                                                                                                                                                                              |
| O repositório                  | Um teste de publicação, nos moldes do de anjulahettige: nenhum endereço privado, endereço MAC, endereço de e-mail, caminho da pasta pessoal ou string com formato de token em nenhum arquivo rastreado; as fixtures só contêm os valores falsos do sanitizador; as actions dos workflows estão fixadas.                                                                                                                                 |
| Uma TV real, sob demanda       | Alguns testes só de leitura que rodam apenas quando um endereço e um arquivo de token são dados no ambiente (nos moldes do `pysamsungtv`). Nunca no CI, nunca uma escrita. Eles permitem que um contribuidor com outro modelo confira o cliente em um minuto.                                                                                                                                                                           |

Regras: os testes passam pelas interfaces públicas do Home Assistant (configurar
a entrada, chamar a ação, ler o estado), um módulo de teste por módulo da
integração
([documentação de testes](https://contributors.home-assistant.io/core/development/tests/));
nenhum teste lê o texto do código-fonte; a cobertura é medida com branches, e o
CI falha abaixo de 95% (regra Prata `test-coverage`).

**Três tipos de evidência, com os mesmos nomes em todo lugar** (fixtures,
`docs/protocol.md`, o checklist manual), nos moldes da tabela de compatibilidade
de anjulahettige: **aceito** quer dizer que a TV respondeu "ok"; **lido de
volta** quer dizer que uma leitura posterior mostrou o novo estado; **visto**
quer dizer que alguém viu na tela. De um comando que foi apenas aceito, não se
sabe se funciona.

### 15.5 Lista de verificações ao vivo na Q70C

Para ser executada uma vez, com supervisão, com a permissão do Rodrigo
([Q4](#20-perguntas-em-aberto-para-o-rodrigo)), com o `scripts/capture.py`. Os
resultados vão para `docs/protocol.md` e para as fixtures.

**A ordem importa.** A metade só de leitura do V17 vem primeiro: ela decide como
todos os itens seguintes podem falar com a TV sem desconectar a integração em
uso. O V1 vem em seguida: ele decide se a promessa principal se sustenta. Nada
emparelha com a TV antes de os dois estarem feitos e de o Rodrigo ter respondido
à [Q17](#20-perguntas-em-aberto-para-o-rodrigo).

**Os itens que mudam uma configuração seguem um único procedimento,** tirado das
regras para contribuidores de bonzanni: ler e registrar o valor original, fazer
a menor mudança reversível, ler de volta, restaurar o original, ler de novo.

| #   | Pergunta                                                                                                                                                                                                                                                                                                                                                                  | Necessário para |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------- |
| V1  | A porta 1516 ainda responde, e o `powerOn` ainda funciona, depois de 1 minuto, 10 minutos, 1 hora e uma noite em modo de espera? Testado duas vezes: sem nada sondando a TV (a integração atual desabilitada), e com uma sondagem a cada minuto. Medido com a captura de energia guiada do script de captura.                                                             | M1              |
| V2  | O que o `PowerState` do REST informa em modo de espera e durante as duas transições, e com que rapidez o REST responde em modo de espera?                                                                                                                                                                                                                                 | M1              |
| V3  | Emparelhamento, feito uma vez, depois do V17: o pop-up e o nome que ele mostra, quanto tempo ele fica na tela, se o token sobrevive a um reinício da TV e a um reinício do Home Assistant, e o que a configuração "Access Notification" da TV muda. Não testados de propósito: Deny, e encher a lista de tokens.                                                          | M1              |
| V4  | Os campos e os valores exatos de `getTVStates`, `getVideoStates` e `getDeviceInformation` na tela inicial, em HDMI, em um aplicativo, com conteúdo HDR e em modo de espera.                                                                                                                                                                                               | M1              |
| V5  | Qual código de erro cada configuração indisponível devolve (modo de som, modo de jogo, brilho de pico, remasterização HDR automática), e o valor bruto que o mapeamento de tons HDR informa.                                                                                                                                                                              | M3              |
| V6  | Tempos: do `powerOff` ao modo de espera; do `powerOn` ao `PowerState: on`; do `powerOn` ao primeiro `getTVStates` válido.                                                                                                                                                                                                                                                 | M1              |
| V7  | Volume e mudo: faixa, devolução do valor aplicado, comportamento com uma saída de som externa, se houver uma.                                                                                                                                                                                                                                                             | M1              |
| V8  | `inputSourceControl`: nomes aceitos, e o que acontece com uma entrada sem nada conectado.                                                                                                                                                                                                                                                                                 | M1              |
| V9  | `remoteKeyControl`: quais nomes de tecla funcionam, e quanto tempo uma tecla leva.                                                                                                                                                                                                                                                                                        | M1              |
| V10 | Se o servidor aceita uma segunda requisição em uma conexão mantida com keep-alive. Conexões sobrepostas não são provocadas de propósito.                                                                                                                                                                                                                                  | M1              |
| V11 | TLS nas portas 1516 e 8002 com as cifras padrão do Home Assistant.                                                                                                                                                                                                                                                                                                        | M1, M2          |
| V12 | Antes de qualquer segundo emparelhamento: o REST responde o status de um aplicativo, e o `visible` acompanha uma abertura? Que entrada o `getTVStates` informa enquanto um aplicativo ou o Samsung Home está na tela? Depois, o canal do controle remoto: o pop-up para um nome de cliente novo, o token, os pings da TV, `ed.installedApp.get`, cada método de abertura. | M2              |
| V13 | Canal de configurações rápidas: ele conecta sem token; quais layers existem (modo de som, modo de jogo); as escritas nessas duas são aplicadas; os pushes chegam.                                                                                                                                                                                                         | M4              |
| V14 | O que a TV anuncia por SSDP e zeroconf, e o nome de host dela no DHCP.                                                                                                                                                                                                                                                                                                    | M5              |
| V15 | Que o endereço MAC na resposta REST é o que aparece em Settings > Support > About this TV para a interface cabeada.                                                                                                                                                                                                                                                       | M1              |
| V16 | Opcional: consumo de energia em modo de espera com e sem a sondagem de um minuto, se houver uma tomada com medidor à mão.                                                                                                                                                                                                                                                 | M1              |
| V17 | O emparelhamento é exclusivo? Primeiro, só lendo: o token que a integração em uso tem funciona a partir da máquina de captura (uma leitura de `powerControl`)? Isso também diz se um token fica preso ao endereço MAC do controlador. Depois, uma vez e com supervisão: após um novo emparelhamento, o token antigo ainda funciona?                                       | M0, M1          |
| V18 | O que a TV responde ao `powerOn` em modo de espera (ok, -32002, uma conexão derrubada), e quanto tempo o REST e o IP Control levam, cada um, para informar "ligada" depois?                                                                                                                                                                                               | M1              |
| V19 | O que aparece na tela depois do `powerOn`: o Samsung Home, ou a última entrada ou o último aplicativo? O mesmo depois do botão de energia do controle remoto da Samsung, para comparação.                                                                                                                                                                                 | M1              |
| V20 | Com os alto-falantes da própria TV selecionados, a leitura e a escrita do modo de som funcionam? Com a saída externa, que volume a TV informa, e qual código recusa um volume absoluto?                                                                                                                                                                                   | M1, M3          |
| V21 | O certificado nas portas 1516 e 8002: o titular e a validade dele, e se a impressão digital é a mesma depois de um reinício da TV, depois de uma noite em modo de espera e, quando chegar uma, depois de uma atualização de firmware.                                                                                                                                     | M1              |
| V22 | Durante a noite do V1: o REST ou o IP Control chegam a informar "ligada" enquanto a tela está desligada, e por quanto tempo?                                                                                                                                                                                                                                              | M1              |

### 15.6 Checklist de testes manuais na TV real

Executado antes de cada release que muda a camada em questão. Ele fica em
`docs/manual-test-checklist.md` a partir do M1, e cada item diz o resultado
esperado.

**Antes de começar**

- [ ] IP Remote habilitado e Power On with Mobile ligado, nas configurações
      avançadas de rede da TV.
- [ ] A entrada da outra integração para esta TV está desabilitada (dois
      controladores sondando a porta 1516 derrubam as conexões um do outro).
- [ ] Já se sabe se esta TV guarda um token só (item V17) e, portanto, se
      emparelhar aqui desconecta a outra integração.

Cada item é marcado com o tipo de evidência em que se apoia: lido de volta, ou
visto na tela ([seção 15.4](#154-o-que-é-testado)).

**Configuração inicial (M1)**

- [ ] Adicionar a TV com um endereço errado interrompe o fluxo com "falha ao
      conectar".
- [ ] Adicionar a TV enquanto ela está em modo de espera pede para ligá-la
      primeiro.
- [ ] O pop-up aparece na TV; "Allow" cria a entrada; o dispositivo mostra
      modelo, ID do modelo, firmware e MAC.
- [ ] Configuração com um token existente: nenhum pop-up aparece, e a entrada é
      criada.
- [ ] A configuração com um token errado mostra "token rejeitado" e nenhum
      pop-up.
- [ ] Deixar o pop-up expirar mostra o erro e permite tentar de novo.
- [ ] Adicionar a mesma TV de novo interrompe o fluxo com "já está configurado".
- [ ] Os IDs de entidade são `media_player.tv` e `remote.tv`.

**Energia (M1)**

- [ ] `turn_off`: o estado é `off` em até 5 s e continua desligado.
- [ ] `turn_on` depois de 30 s, 10 minutos, 1 hora e uma noite inteira: o estado
      é `on` em até 15 s todas as vezes.
- [ ] `turn_on` duas vezes seguidas: a TV continua ligada.
- [ ] `turn_on` seguido imediatamente de `select_source` HDMI 2: a TV liga em
      HDMI 2.
- [ ] Desligada e ligada com o controle remoto da Samsung: o Home Assistant
      acompanha em até 12 s nos dois sentidos.
- [ ] Uma noite em modo de espera: o histórico do reprodutor de mídia não mostra
      nenhum "ligado".
- [ ] `volume_set` enquanto a TV está ligando: ele é aplicado assim que a TV
      termina de ligar.
- [ ] Fora da tomada por cinco minutos: estado `off`, sensor "Controle IP"
      desligado, uma linha no log; de volta à tomada: ela se recupera sem
      recarregamento.
- [ ] Home Assistant reiniciado com a TV em modo de espera: as entidades voltam
      como `off`, e o `turn_on` funciona.
- [ ] As automações "Luzes da TV" disparam nas duas transições.

**Volume e entradas (M1)**

- [ ] Volume ajustado para 10 e para 25: a TV mostra o mesmo número.
- [ ] O volume alterado com o controle remoto da Samsung aparece em até 10 s.
- [ ] Mudo ligado e desligado.
- [ ] Cada entrada conectada pode ser selecionada; o `source` acompanha uma
      mudança feita com o controle remoto da Samsung.
- [ ] Qualquer comando com a TV desligada falha com "A TV está desligada", em
      português.

**Controle remoto (M1, depois M2)**

- [ ] `remote.send_command` com Home, setas, Enter, Return.
- [ ] `num_repeats` 3 com `delay_secs` 0,5.
- [ ] Uma tecla desconhecida dá um erro legível que lista as teclas suportadas.
- [ ] M2: um código `KEY_*` fora do conjunto do IP Control; `hold_secs` 2 em uma
      seta.

**Reautenticação e reconfiguração (M1)**

- [ ] Home Assistant removido da lista de dispositivos da TV: uma reautenticação
      aparece em até um minuto, o reprodutor de mídia fica indisponível, e
      emparelhar de novo restaura tudo sem mexer nos IDs de entidade.
- [ ] A reconfiguração com o mesmo endereço dá certo; com o endereço de outro
      dispositivo, ela é interrompida.
- [ ] Com uma impressão digital errada colocada à mão na entrada, em uma
      instância de teste: nada é enviado à TV, e o fluxo pede para confirmar o
      certificado.

**Diagnósticos (M1)**

- [ ] O arquivo baixado não contém nenhum token, UUID, MAC, número de série,
      impressão digital ou endereço.
- [ ] Com a entrada da outra integração presente, o arquivo cita o domínio dela.

**Aplicativos (M2)**

- [ ] A lista de aplicativos bate com a da TV; os aplicativos selecionados
      aparecem como fontes.
- [ ] Abrir a Netflix e o YouTube funciona; o `app_name` acompanha; sair do
      aplicativo com o controle remoto da Samsung o limpa.

**Imagem e som (M3)**

- [ ] Cada modo de imagem pode ser selecionado; um modo alterado com o controle
      remoto da Samsung aparece em até 10 s; o mesmo durante a reprodução de
      HDR.
- [ ] Luz de fundo em 10 e em 40; depois de uma mudança de modo de imagem, o
      número mostra o valor próprio daquele modo em até 10 s.
- [ ] Não existe entidade para brilho de pico, remasterização HDR automática ou
      mapeamento de tons HDR se a TV nunca respondeu a eles.
- [ ] Reiniciar: a TV reinicia e todas as entidades se recuperam.

**Configurações rápidas (M4)**

- [ ] As entradas têm os nomes que a própria TV dá; uma entrada desconectada
      some.
- [ ] O modo de som e o modo de jogo mudam na TV; uma mudança feita com o
      controle remoto da Samsung aparece em até 2 s.
- [ ] Os ícones dos aplicativos aparecem no cartão do reprodutor de mídia.

**Traduções (toda release)**

- [ ] Com o perfil em português, nenhum texto em inglês aparece no fluxo, nas
      entidades, nos erros nem nos reparos; com o perfil em inglês, nenhum em
      português.

## 16. Estrutura do repositório, ferramentas, CI e releases

O repositório é o
[`kanso-labs/home-assistant-smart-tv`](https://github.com/kanso-labs/home-assistant-smart-tv),
um repositório público da organização `kanso-labs`. Tudo aqui segue três coisas
que a organização já tem, a não ser quando uma diferença é declarada:

- as
  [convenções](https://github.com/kanso-labs/.github/blob/main/CONVENTIONS.md)
  dela e as páginas de engenharia sobre
  [commits e releases](https://docs.kansolabs.org/engineering/commits-and-releases),
  [Renovate](https://docs.kansolabs.org/engineering/renovate) e
  [acompanhamento de projetos](https://docs.kansolabs.org/engineering/project-tracking);
- os workflows e as actions compartilhados dela em
  [kanso-labs/actions](https://github.com/kanso-labs/actions#readme), na v4.9.1;
- a única integração de Home Assistant que ela já tem,
  [kanso-labs/home-assistant-robot-vacuum-map](https://github.com/kanso-labs/home-assistant-robot-vacuum-map),
  na v0.14.1, chamada de "o precedente" daqui em diante, cujo
  [`AGENTS.md`](https://github.com/kanso-labs/home-assistant-robot-vacuum-map/blob/main/AGENTS.md)
  registra o motivo de cada escolha feita.

As diferenças em relação ao precedente são três, todas acréscimos: mypy e
pre-commit (o briefing pede os dois; o precedente não tem nenhum), e
`ruff format` (o precedente só faz lint do Python dele, porque acompanha a
formatação de um upstream; nós não temos upstream).

### 16.1 Estrutura

```text
.
├── .github/
│   ├── dependabot.yaml            só atualizações de segurança
│   ├── renovate.json              estende o preset da organização
│   └── workflows/
│       ├── add-to-project.yaml
│       ├── dependabot-auto-merge.yaml
│       ├── lint.yaml
│       ├── release-please.yaml
│       ├── renovate-command.yaml
│       └── test.yaml
├── .gitattributes                 * text=auto eol=lf
├── .gitignore
├── .pre-commit-config.yaml
├── .prettierignore                CHANGELOG.md, LICENSE.md, snapshots, fixtures
├── .prettierrc
├── .release-please-manifest.json
├── .tool-versions                 python, uv (mise)
├── AGENTS.md                      comandos, convenções, a regra de clean room, as regras de trabalho
├── CLAUDE.md                      aponta para o AGENTS.md
├── CHANGELOG.md                   escrito pelo release-please
├── LICENSE.md                     o texto MIT da organização
├── README.md
├── custom_components/smart_tv/    seção 10.2
├── docs/
│   ├── plan.md                    este plano (o original em inglês)
│   ├── plan.pt-BR.md              este arquivo, mantido em sincronia com o original
│   ├── protocol.md                fatos de protocolo das nossas próprias capturas (M0)
│   ├── limitations.md             limites medidos de TVs e firmwares, com data (M1)
│   └── manual-test-checklist.md   seção 15.6 (M1)
├── hacs.json
├── pyproject.toml
├── release-please-config.json
├── scripts/capture.py
├── tests/
│   ├── conftest.py
│   ├── fakes/
│   ├── fixtures/q70c/
│   ├── samsung/                   testes dos clientes, sem Home Assistant
│   ├── snapshots/
│   ├── test_publication.py        nenhum dado privado em nenhum arquivo rastreado (M0)
│   └── test_*.py                  um por módulo da integração
└── uv.lock
```

Ausentes de propósito: um guia de contribuição, uma política de segurança, uma
página de suporte, um código de conduta, templates de issue e um template de
pull request. O GitHub serve as cópias da organização, a partir de
[`kanso-labs/.github`](https://github.com/kanso-labs/.github#readme), para todo
repositório que não tem as suas, e uma cópia local substitui o arquivo da
organização inteiro, sem mesclagem
([documentação do GitHub](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file)).
Também não há arquivo `CODEOWNERS`: o precedente não tem, e a organização não
tem times.

O `AGENTS.md` repete as convenções compartilhadas da organização sob o título
"Shared with the other kanso-labs repositories", como todo repositório faz, e
lista onde este se afasta delas: o `manifest.json` mantém `domain` e `name` em
primeiro lugar porque o hassfest exige, e os commits `deps` não geram release
aqui ([16.5](#165-releases-e-versões)).

Ele também traz as regras de trabalho deste repositório. A primeira é a regra de
clean room da [seção 4](#4-licenciamento-e-regras-de-clean-room). As outras três
vêm do levantamento, principalmente das regras para contribuidores de bonzanni
([seção 6.2](#62-as-ideias-e-onde-elas-entram-neste-plano)):

1. **Medir antes de fixar um contrato.** Um comportamento da TV só é escrito no
   código depois de ter sido capturado em uma TV de verdade. O que o fork, outro
   projeto, os documentos da Samsung ou outro modelo dizem é uma hipótese até
   lá, e o código escrito a partir de uma hipótese diz isso em um comentário e
   em `docs/protocol.md`.
2. **Testar uma configuração com segurança.** Registrar o valor original, fazer
   a menor mudança reversível, ler de volta, restaurar o original, ler de novo.
3. **Nenhum emparelhamento sem uma pessoa.** Nenhum script, teste ou agente
   chama `createAccessToken` a não ser que o dono da TV tenha pedido isso
   naquela sessão: a chamada põe um pop-up na tela e pode desconectar outro
   controlador.

E uma observação sobre a máquina de desenvolvimento: ela roda sob o WSL2, cuja
rede pode não deixar passar broadcasts limitados, então um teste de Wake-on-LAN
ou de SSDP feito a partir dela não prova nada até que o mesmo teste tenha sido
rodado no host do Home Assistant.

### 16.2 Ferramentas e versões fixadas

Versões consultadas em 2026-12-22. Todas são fixadas com exatidão e mantidas em
dia pelo Renovate.

| Ferramenta                       | Versão                                             | Uso                                                                                                                           |
| -------------------------------- | -------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------- |
| Python                           | 3.14 (último patch; 3.14.11 hoje)                  | O Home Assistant 2026.12 exige 3.14.2 ou mais novo. Atualizações minor e major desabilitadas no Renovate, como no precedente. |
| mise                             | `.tool-versions`                                   | Instala o Python e o uv localmente e no CI (`jdx/mise-action@v5.6.2`).                                                        |
| [uv](https://docs.astral.sh/uv/) | 0.14.0                                             | Grupos de dependências, arquivo de lock. `package = false`: o repositório não é um pacote Python.                             |
| Home Assistant                   | 2026.12.3                                          | Nos grupos `test` e `typing`.                                                                                                 |
| pytest-homeassistant             | 2026.12.3                                          | O mesmo número do Home Assistant, de propósito.                                                                               |
| pytest-cov                       | 7.1.0                                              | Cobertura, com branches.                                                                                                      |
| ruff                             | 0.17.8                                             | Lint e formatação, `target-version = "py314"`, comprimento de linha 120, como no precedente.                                  |
| mypy                             | 2.5.0                                              | `strict = true` para `custom_components/`; a regra Platina `strict-typing`.                                                   |
| pre-commit                       | 4.7.0                                              | Só hooks locais ([16.3](#163-pre-commit)).                                                                                    |
| Prettier                         | 3.10.3                                             | YAML, JSON e Markdown, com o `.prettierrc` do precedente.                                                                     |
| hassfest                         | imagem `ghcr.io/home-assistant/hassfest:2026.12.3` | Validação do manifesto, das traduções e dos serviços.                                                                         |
| Validação do HACS                | imagem `ghcr.io/hacs/action:2.0.5`                 | Validação do repositório para o Marketplace.                                                                                  |

O `pyproject.toml` só guarda a configuração das ferramentas, com
`version = "0.0.0"` porque o uv precisa de uma: os grupos de dependências `lint`
(ruff), `typing` (mypy, Home Assistant) e `test` (Home Assistant,
pytest-homeassistant, pytest-cov); as opções do pytest do guia de testes do
Marketplace (`asyncio_mode = "auto"`,
`asyncio_default_fixture_loop_scope = "function"`, `addopts = "-p no:respx"`,
`pythonpath = ["."]`, `testpaths = ["tests"]`); cobertura com `branch = true` e
a integração como origem.

O `.github/renovate.json` estende `config:recommended` e depois
`local>kanso-labs/.github:renovate-config`, nessa ordem, e acrescenta o que o do
precedente tem: um grupo "Home Assistant" para a imagem do hassfest, o
`homeassistant` e o `pytest-homeassistant`; nenhuma versão minor nova do Python;
e o gerenciador personalizado que lê as versões de ferramentas fixadas no `env`
de um workflow. Com o preset da organização, as atualizações minor e patch são
mescladas sozinhas quando `Lint` e `Test` passam, de modo que uma release mensal
do Home Assistant que não quebra nada entra sem tomar o tempo de ninguém, e uma
que quebra alguma coisa para como uma pull request vermelha.

### 16.3 pre-commit

O `.pre-commit-config.yaml` roda, nos arquivos alterados, os mesmos comandos que
o CI roda: `ruff check --fix`, `ruff format`, `mypy`, Prettier, mais os hooks
básicos de higiene (fim de arquivo, espaços em branco no fim da linha,
marcadores de conflito de merge, arquivos grandes). Os hooks são locais e chamam
as ferramentas fixadas por `uv run` e `npx`, então existe um conjunto de
versões, não dois. O CI não roda o pre-commit; ele roda as ferramentas
diretamente, como no precedente, e continua sendo a barreira.

### 16.4 CI em runners hospedados pelo GitHub

Todo job roda em `ubuntu-latest`. O repositório é público, então os runners
hospedados pelo GitHub não custam nada e não consomem os minutos incluídos da
organização
([documentação do GitHub](https://docs.github.com/en/billing/concepts/product-billing/github-actions)).
O runner self-hosted da organização e a variável `CI_RUNNER` dele existem para
os repositórios privados dela; essa variável não é visível para um repositório
público, então os workflows chamadores abaixo não passam `runs-on` para os
workflows compartilhados, que assim ficam em `ubuntu-latest`
([README das actions compartilhadas](https://github.com/kanso-labs/actions#readme)).

As actions são fixadas em tags de release exatas (`actions/checkout@v7.0.1`,
`jdx/mise-action@v5.6.2`, `actions/upload-code-coverage@v1.4.4`,
`kanso-labs/actions@v4.9.1`).

| Arquivo                      | `name:`               | Quando roda                                               | O que é                                                                                                                        |
| ---------------------------- | --------------------- | --------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ |
| `lint.yaml`                  | Lint                  | toda pull request, pushes para `main`, toda noite, manual | Jobs deste próprio repositório, abaixo.                                                                                        |
| `test.yaml`                  | Test                  | toda pull request, pushes para `main`                     | Jobs deste próprio repositório, abaixo.                                                                                        |
| `release-please.yaml`        | Release Please        | pushes para `main`, todo dia às 12:15 UTC, manual         | Chama o `_release-please.yaml` compartilhado ([16.5](#165-releases-e-versões)).                                                |
| `add-to-project.yaml`        | Add to project        | uma issue aberta ou reaberta                              | Chama o `_add-to-project.yaml` compartilhado com a URL do projeto do produto.                                                  |
| `dependabot-auto-merge.yaml` | Dependabot auto-merge | pull requests abertas pelo Dependabot                     | Chama o `_dependabot-auto-merge.yaml` compartilhado: as correções de segurança são mescladas sozinhas quando os checks passam. |
| `renovate-command.yaml`      | Renovate command      | um comentário em uma pull request                         | Chama o `_renovate-command.yaml` compartilhado, para que o `@renovate rebase` funcione.                                        |

`Lint` e `Test` rodam em toda pull request, não só nas que vão para `main`,
porque o trabalho entra como pull requests empilhadas. O `Lint` também roda toda
noite porque os checks do HACS mudam por baixo de um repositório que não muda.

O **`lint.yaml`** tem `permissions: contents: read` e estes jobs:

| Job                    | O que roda                                                                                                                                                    |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Validate with HACS     | A imagem do HACS, categoria `integration`. O `brands` é ignorado como no precedente, até o HACS lançar o check que lê a pasta `brand/` da própria integração. |
| Validate with hassfest | A imagem do hassfest na versão do Home Assistant em uso.                                                                                                      |
| Check the brand icon   | O `brand/icon.png` existe.                                                                                                                                    |
| Lint Python            | `uv run --locked --only-group lint ruff check` e `ruff format --check`.                                                                                       |
| Check types            | `uv run --locked --no-default-groups --group typing mypy`.                                                                                                    |
| Check formatting       | `npx --yes prettier@<pinned> --check .`.                                                                                                                      |
| Lint workflows         | `kanso-labs/actions/lint-workflows` (actionlint).                                                                                                             |
| Lint                   | Falha a não ser que todos os jobs acima tenham dado certo. É este o check que o ruleset exige.                                                                |

O **`test.yaml`** roda
`uv run --locked --no-default-groups --group test pytest --cov=custom_components/smart_tv --cov-report=xml:coverage/cobertura-coverage.xml --cov-fail-under=95`,
envia o relatório com `actions/upload-code-coverage` (que precisa da permissão
`code-quality: write`, e tem `fail-on-error: false` para que uma
indisponibilidade ali não segure um merge com os testes verdes), e termina em um
job chamado `Test`, para o ruleset.

Mais dois checks aparecem em uma pull request sem um workflow neste repositório,
como no precedente: a configuração padrão do CodeQL e a revisão de código do
Copilot. Os dois são configurações do repositório; veja a
[16.7](#167-padrões-da-organização-e-onboarding). Uma coisa a esperar do CodeQL:
a porta 1516 da TV apresenta um certificado autoassinado, então o nosso cliente
não o verifica contra uma autoridade; em vez disso, ele fixa a impressão digital
do certificado ([10.3](#103-clientes-de-protocolo)). Um scanner pode apontar a
conexão mesmo assim. A resposta é dispensar o alerta com esse motivo registrado
por escrito, como o precedente faz para a cifra que o fabricante dele impõe, e
isso fica registrado no `AGENTS.md`.

As pull requests são mescladas por squash, com o título da pull request como o
único commit em `main`. Nada confere esse título aqui, como no precedente, então
um tipo errado passa em silêncio: o título faz parte dos critérios de aceitação
de toda pull request na [seção 18](#18-marcos-e-pull-requests).

Os três chamadores que reagem a issues, a comentários e ao Dependabot só rodam a
partir da cópia que está no branch padrão, então cada um é mesclado primeiro e
comprovado depois
([README das actions compartilhadas](https://github.com/kanso-labs/actions#readme)).

### 16.5 Releases e versões

O Marketplace instala uma integração a partir das releases dela no GitHub, então
nada chega a uma instância instalada até que uma release seja criada.

- **Quem as cria é o release-please**, pelo workflow compartilhado
  [`_release-please.yaml`](https://github.com/kanso-labs/actions/blob/v4.9.1/.github/workflows/_release-please.yaml)
  em uma tag fixada, exatamente como o precedente o chama: um push para `main`
  mantém a pull request de release atualizada; a execução diária das 12:15 UTC
  (09:15 em São Paulo) é a única que a mescla, de modo que um dia de merges sai
  como uma única release; uma execução manual propõe de novo uma que ficou
  travada. O chamador é o dono do grupo de `concurrency` `release-please`, com
  `cancel-in-progress: false`, e concede apenas `contents: read`, porque quem
  escreve é o token do aplicativo.
- **Nada precisa ser criado para isso.** Os segredos que o chamador passa,
  `RELEASE_PLEASE_CLIENT_ID` e `RELEASE_PLEASE_PRIVATE_KEY`, são segredos da
  organização e já estão visíveis para este repositório (nomes conferidos em
  2026-12-22), e o GitHub App da Kanso Labs está instalado em todos os
  repositórios da organização.
- **Só esse aplicativo pode criar tags.** O ruleset de tags da organização,
  `kanso-labs-release-tags`, já está ativo aqui: criar, mover ou apagar uma tag
  `v*` é recusado para todos os demais. Uma release não pode receber a tag à
  mão, e o caminho de reserva com `GITHUB_TOKEN` do workflow compartilhado não
  consegue criar releases nesta organização.
- **`release-please-config.json`**, como o do precedente: um pacote na raiz,
  `release-type: simple`, `bump-minor-pre-major: true`,
  `initial-version: 0.1.0`, `include-component-in-tag: false`, tags
  `v<version>`, e `extra-files` apontando para `$.version` no `manifest.json`. A
  versão do manifesto nunca é editada à mão. Sem `bootstrap-sha`: o histórico
  começa com o nosso próprio primeiro commit.
- **`feat` e `fix` geram release, e mais nada gera.** Abaixo da 1.0.0, um `feat`
  leva a uma minor e um `fix` a uma patch, e o mesmo vale para uma mudança
  incompatível marcada com `!`. O `changelog-sections` mostra Features, Bug
  Fixes, Performance Improvements e Reverts, e esconde todos os outros tipos.
- **O `deps` fica escondido, ao contrário do padrão da organização.** O preset
  compartilhado do Renovate dá às atualizações dele o tipo `deps`, e a maioria
  dos repositórios lança uma patch para elas. Aqui, como no precedente, todo
  commit pertence ao único pacote da raiz, então um `deps` visível transformaria
  cada atualização do ruff ou de uma action em uma release que o Marketplace
  oferece como uma atualização que não muda nada. A exceção de costume, um
  requisito de runtime com o tipo `fix`, não aparece: o manifesto não tem
  requisitos. O template de pull request da organização diz "`fix:` / `deps:` a
  patch release"; o `AGENTS.md` registra que `deps` não gera release aqui.
- **Uma mudança incompatível leva a nota de migração no corpo da pull request**,
  em um bloco `BEGIN_COMMIT_OVERRIDE`, porque o squash só guarda o título
  ([commits e releases](https://docs.kansolabs.org/engineering/commits-and-releases)).
  **O que conta como incompatível:** um ID único alterado, uma chave de entidade
  removida ou renomeada, uma opção ou um layout da entrada de configuração
  alterado que não pode ser migrado, uma ação removida.
- **Dois números de versão são escolhidos; o resto acompanha os merges.** O
  workflow de release é adicionado como a **última** pull request do M1, de modo
  que a primeira release é uma v0.1.0 utilizável e não um esqueleto. Daí em
  diante, todo dia com um `feat` ou um `fix` mesclado produz uma release, e cada
  `feat` leva à próxima minor, então os marcos M2 a M4 não correspondem a uma
  versão cada (o precedente foi da v0.1.0 à v0.14.1 em onze semanas). A
  **1.0.0** é lançada quando os critérios de aceitação do M5 passam, definindo
  `release-as` como `1.0.0` no `release-please-config.json` na última pull
  request do M5 e removendo-o na seguinte. Um rodapé de commit `Release-As:` não
  funcionaria: o merge por squash guarda o título e descarta o corpo.
- **Formatação do manifesto.** O release-please reescreve o `manifest.json` com
  `JSON.stringify`, que põe cada item de array em uma linha própria. Por isso o
  `.prettierrc` faz o parse desse único arquivo com `json-stringify`, como o do
  precedente; sem isso, toda pull request de release falha no
  `Check formatting`.
- **Duas armadilhas que o precedente registrou.** Depois que existe uma release,
  o HACS valida a release mais recente além da ref enviada, e uma pull request
  de release mesclada segundos antes de a tag dela poder ser lida falha nesse
  check uma vez; rode-o de novo antes de procurar um problema de verdade. E o
  GitHub inicia uma execução agendada horas depois do cron dela (uma mediana de
  cinco horas, medida pela organização), e desabilita um agendamento depois de
  60 dias sem atividade no repositório.
- As entradas de configuração levam `VERSION` e `MINOR_VERSION`; qualquer
  mudança nos dados guardados vem com `async_migrate_entry` e um teste.

### 16.6 `manifest.json`, `hacs.json` e a instalação pelo Marketplace

Manifesto planejado. `domain` e `name` vêm primeiro porque o hassfest exige; as
outras chaves estão em ordem alfabética; os arrays estão escritos do jeito que o
release-please vai reescrevê-los.

<!-- prettier-ignore -->
```json
{
  "domain": "smart_tv",
  "name": "Smart TV",
  "categories": [
    "media_entertainment.tv_streaming"
  ],
  "codeowners": [
    "@rodrigoscna"
  ],
  "config_flow": true,
  "connectivity": [
    "network"
  ],
  "documentation": "https://github.com/kanso-labs/home-assistant-smart-tv",
  "integration_type": "device",
  "iot_class": "local_polling",
  "issue_tracker": "https://github.com/kanso-labs/home-assistant-smart-tv/issues",
  "requirements": [],
  "version": "0.0.0"
}
```

- `categories` e `connectivity` são opcionais para uma integração personalizada
  e alimentam os filtros do Marketplace. Os valores são os que a `samsungtv` do
  core usa; o hassfest avisa sobre um valor que não conhece, e o check do HACS
  falha com um
  ([categorias](https://contributors.home-assistant.io/core/integrations/categories/),
  [conectividade](https://contributors.home-assistant.io/core/integrations/connectivity/),
  [post do blog](https://contributors.home-assistant.io/blog/2026/12/03/marketplace-connectivity/)).
- `codeowners` cita uma pessoa, como o manifesto do precedente. A organização
  não tem times para citar no lugar; a confirmar
  ([Q13](#20-perguntas-em-aberto-para-o-rodrigo)).
- `documentation` é o repositório, cujo README é a documentação, como no
  precedente.
- As chaves de descoberta (`ssdp`, `zeroconf`, `dhcp`) são acrescentadas no M5.

`hacs.json` planejado
([referência](https://contributors.home-assistant.io/marketplace/reference/hacs-json/)):

```json
{
  "homeassistant": "2026.12.0",
  "name": "Smart TV"
}
```

O que o Marketplace precisa do repositório
([como funciona](https://contributors.home-assistant.io/marketplace/how-it-works/),
[estrutura do repositório](https://contributors.home-assistant.io/marketplace/reference/repository-structure/),
[validação](https://contributors.home-assistant.io/marketplace/reference/validation/)):
um repositório público no GitHub com uma integração em `custom_components/`, o
`hacs.json` na raiz, uma descrição, tópicos, issues habilitadas, as chaves do
manifesto acima, as imagens da marca na pasta `brand/` da integração (lidas dali
desde o Home Assistant 2026.3) e pelo menos uma release publicada, cuja tag é a
versão que os usuários veem e cujo corpo são as notas de release da atualização.
O repositório é público e tem issues habilitadas; a descrição e os tópicos dele
ainda estão vazios ([16.7](#167-padrões-da-organização-e-onboarding)).

Como um usuário instala
([documentação do usuário](https://www.home-assistant.io/integrations/marketplace/)):

1. Configurações > Marketplace > Adicionar a partir de link, e informar
   `kanso-labs/home-assistant-smart-tv`; ou usar o botão do README, que leva a
   `https://my.home-assistant.io/redirect/marketplace_repository/?owner=kanso-labs&repository=home-assistant-smart-tv&category=integration`.
   Adicionar um repositório a partir de um link precisa da conexão do Home
   Assistant com o GitHub (um login por dispositivo, feito uma única vez, que
   não pede acesso a repositórios privados).
2. Instalar. Uma integração com fluxo de configuração carrega sem reinício na
   primeira instalação.
3. Adicionar a integração: Configurações > Dispositivos e serviços > Adicionar
   integração, ou
   `https://my.home-assistant.io/redirect/config_flow_start/?domain=smart_tv`.
4. Atualizações: para um repositório adicionado a partir de um link, o
   Marketplace consulta o GitHub a cada 48 horas; depois de uma atualização, o
   Home Assistant pede um reinício.

O README abre com a fileira de badges do precedente, apontada para este
repositório:

| Badge       | Imagem                                                                                                    | Leva a                                                                              |
| ----------- | --------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| Lint        | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/lint.yaml/badge.svg?branch=main` | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/lint.yaml` |
| Test        | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/test.yaml/badge.svg?branch=main` | `https://github.com/kanso-labs/home-assistant-smart-tv/actions/workflows/test.yaml` |
| Release     | `https://img.shields.io/github/v/release/kanso-labs/home-assistant-smart-tv`                              | `https://github.com/kanso-labs/home-assistant-smart-tv/releases/latest`             |
| Marketplace | `https://my.home-assistant.io/badges/marketplace_repository.svg`                                          | o link do Marketplace do passo 1                                                    |
| Licença     | `https://img.shields.io/badge/license-MIT-blue.svg`                                                       | `./LICENSE.md`                                                                      |

A seção de configuração do README declara os pré-requisitos em que, segundo o
levantamento, os usuários tropeçam em outras integrações: o Home Assistant e a
TV na mesma sub-rede; IP Remote e Power On with Mobile habilitados; a "Access
Notification" da TV definida como "First Time Only"; o nome que o nosso pop-up
mostra na TV, para que um pop-up com outro nome possa ser atribuído a outra
integração; e que a TV pode guardar um único emparelhamento, com o que fazer
quando outra integração está configurada para a mesma TV.

Os badges e as notas de desenvolvimento ficam entre
`<!-- ha-marketplace:exclude-start -->` e o marcador de fim correspondente,
então ficam fora da página do Marketplace
([post do blog](https://contributors.home-assistant.io/blog/2026/11/25/leave-readme-sections-out-of-the-marketplace/)).

A listagem no **catálogo** do Marketplace é um passo separado e posterior
([Q13](#20-perguntas-em-aberto-para-o-rodrigo)): uma pull request para
`hacs/default` a partir de uma conta pessoal, revisada ao longo de meses
([guia do catálogo](https://contributors.home-assistant.io/marketplace/guides/catalog/)).

### 16.7 Padrões da organização e onboarding

O repositório foi transferido para a `kanso-labs` em 2026-12-22. Tudo o que está
abaixo foi lido naquele dia pela API do GitHub; nada foi alterado, a não ser o
`origin` deste checkout, que agora aponta para o novo local.

**O que já vale, sem nada a fazer:**

| O quê                                                                                                                                                                  | De onde vem                                                                                                                    | Efeito aqui                                                                                                                      |
| ---------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------------------------------------- |
| Guia de contribuição, política de segurança, página de suporte, código de conduta, declaração de acessibilidade, formulário de relato de bug, template de pull request | `kanso-labs/.github`, servido pelo GitHub                                                                                      | Este repositório não acrescenta nenhum deles. Uma substituição seria declarada no `AGENTS.md`.                                   |
| Ruleset de tags `kanso-labs-release-tags`                                                                                                                              | Ruleset da organização, ativo neste repositório                                                                                | Só o GitHub App da Kanso Labs cria, move ou apaga tags `v*`.                                                                     |
| O GitHub App da Kanso Labs                                                                                                                                             | Instalado em todos os repositórios da organização                                                                              | Pull requests de release, automação de projetos, o comando do Renovate.                                                          |
| Segredos `RELEASE_PLEASE_CLIENT_ID`, `RELEASE_PLEASE_PRIVATE_KEY`, `RENOVATE_CLIENT_ID`, `RENOVATE_PRIVATE_KEY`                                                        | Segredos do Actions da organização, visíveis para este repositório                                                             | Os chamadores os passam. O `CODECOV_TOKEN` também está visível e não é usado: a cobertura vai para o GitHub, como no precedente. |
| Tipos de issue Epic, Feature, Bug, Task, Decision, Spike; campos de issue Priority e Effort                                                                            | Configurações da organização                                                                                                   | Usados como diz o [padrão de projetos](https://github.com/kanso-labs/.github/blob/main/PROJECTS.md).                             |
| Varredura de segredos (secret scanning) com proteção no push                                                                                                           | Já ligada neste repositório                                                                                                    | Um token colado em uma fixture é recusado no push.                                                                               |
| O preset compartilhado do Renovate                                                                                                                                     | [`renovate-config.json`](https://github.com/kanso-labs/.github/blob/main/renovate-config.json), lido de `main` a cada execução | Atualizações com o tipo `deps`, actions com o tipo `ci`, atualizações minor e patch mescladas sozinhas.                          |

**O que este repositório ainda precisa.** São configurações, não arquivos. Elas
precisam de um owner da organização ou do papel de admin do repositório, então
são um sinal verde do Rodrigo e não uma pull request
([Q2](#20-perguntas-em-aberto-para-o-rodrigo)). A coluna de alvo é o que o
precedente tem hoje.

| Configuração                                                 | Agora                  | Alvo                                                                                                                                                                                                                                                                     | Quando                                                                                                                    |
| ------------------------------------------------------------ | ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------- |
| Descrição e tópicos                                          | vazios                 | Uma linha de descrição; tópicos `hacs`, `hacs-integration`, `home-assistant`, `ip-control`, `samsung`, `samsung-tv`, `smart-tv`, `tizen`                                                                                                                                 | Antes de o `lint.yaml` entrar: a validação do HACS falha sem os dois.                                                     |
| Métodos de merge                                             | merge, squash e rebase | Só squash, com o título da pull request como título do commit e o corpo vazio                                                                                                                                                                                            | Antes da primeira pull request.                                                                                           |
| Auto-merge, exclusão dos head branches, o botão de atualizar | desligados             | ligados                                                                                                                                                                                                                                                                  | Antes da primeira pull request. O Renovate e o Dependabot mesclam pelo auto-merge.                                        |
| Wiki                                                         | ligada                 | desligada                                                                                                                                                                                                                                                                | A qualquer momento.                                                                                                       |
| Alertas e atualizações de segurança do Dependabot            | desligados             | ligados                                                                                                                                                                                                                                                                  | Junto com o primeiro `uv.lock`.                                                                                           |
| Relato privado de vulnerabilidades                           | desligado              | ligado; a política de segurança da organização diz que ele está ligado em todo repositório                                                                                                                                                                               | A qualquer momento.                                                                                                       |
| Configuração padrão do CodeQL                                | não configurada        | Linguagens `actions` e `python`, consultas padrão                                                                                                                                                                                                                        | Quando o primeiro código Python estiver em `main`.                                                                        |
| Ruleset de branch `Default` em `main`                        | ausente                | Sem exclusão, sem force push; checks obrigatórios `Lint` e `Test`; resultados do CodeQL (erros, e alertas de segurança de nível alto ou acima); qualidade de código (erros); revisão de código do Copilot em todo push, incluindo rascunhos; bypass para owners e admins | Logo depois que `lint.yaml` e `test.yaml` estiverem em `main`: um check obrigatório que ninguém reporta bloqueia o merge. |
| Labels                                                       | os padrões do GitHub   | O [`labels.yaml`](https://github.com/kanso-labs/.github/blob/main/labels.yaml) da organização: os padrões aposentados apagados, `good first issue` e `help wanted` mantidos; os bots criam as deles                                                                      | Uma vez, à mão ou com uma execução do `_sync-labels.yaml` compartilhado.                                                  |
| Token padrão dos workflows                                   | leitura                | O precedente tem escrita. Deixar em leitura: todo chamador declara o que precisa                                                                                                                                                                                         | Rever só se o primeiro merge do Dependabot falhar por permissões.                                                         |

**O que muda fora deste repositório:**

1. **A lista do Renovate.** Uma linha no
   [`config.js` do kanso-labs/renovate](https://github.com/kanso-labs/renovate/blob/main/config.js):
   `'kanso-labs/home-assistant-smart-tv'` em `repositories`. Essa é a adesão
   inteira, e um repositório que chama as actions compartilhadas precisa estar
   na lista, porque o Renovate é a única coisa que atualiza aquelas tags fixadas
   ([página do Renovate](https://docs.kansolabs.org/engineering/renovate)). O
   comando `@renovate` também recusa um repositório que não está na lista.
2. **Um projeto para o produto.** O padrão é um projeto por produto, e cada
   produto de Home Assistant tem o seu (o
   [Robot Vacuum Map](https://github.com/orgs/kanso-labs/projects/7) é um). Um
   projeto "Smart TV" é copiado do Default Project Template e vinculado a este
   repositório; a URL dele vai para o `add-to-project.yaml`, que não pode ser
   escrito antes de o projeto existir.
3. **Depois, opcional:** páginas para o produto em
   [docs.kansolabs.org](https://docs.kansolabs.org/home-assistant/robot-vacuum-map/introduction),
   como o robot vacuum map tem ([Q15](#20-perguntas-em-aberto-para-o-rodrigo)).

**Como o trabalho é acompanhado**, seguindo o padrão de projetos:

- Um Epic por marco da [seção 18](#18-marcos-e-pull-requests), com uma sub-issue
  por pull request. O título de uma issue é o título em Conventional Commits da
  pull request; o tipo dela é Feature ou Task; a ordem vem dos vínculos de
  blocked-by.
- As perguntas em aberto da [seção 20](#20-perguntas-em-aberto-para-o-rodrigo)
  viram issues do tipo Decision, cada uma com a sua recomendação. Os itens de
  verificação ao vivo da
  [seção 15.5](#155-lista-de-verificações-ao-vivo-na-q70c) viram issues do tipo
  Spike, o V1 primeiro.
- Os milestones do GitHub recebem o nome da release que contêm, então são dois:
  `v0.1.0` para o M1 e `v1.0.0` para o M5. O precedente tem um, `v0.1.0`.
- Uma pull request fecha a issue dela com `Closes #N`. O precedente registra que
  o vínculo nem sempre foi reconhecido lá, então a issue é conferida depois de
  cada merge.

**O primeiro commit.** O repositório não tem commits, então não há um branch
contra o qual abrir a primeira pull request. Por isso o M0 começa com um único
push direto para `main` com o menor conteúdo possível, `README.md` e
`LICENSE.md`, feito antes de o ruleset existir. Tudo depois dele é uma pull
request.

## 17. Meta da escala de qualidade por marco

A Integration Quality Scale, a escala de qualidade de integrações do Home
Assistant, tem 54 regras em quatro níveis: Bronze 20, Prata 10, Ouro 21, Platina
3 ([regras](https://contributors.home-assistant.io/core/quality-scale/rules/)).
Uma integração personalizada não recebe nível nenhum do projeto Home Assistant:
"the rules of the scale are still a good guide"
([níveis](https://contributors.home-assistant.io/core/quality-scale/tiers/)).
Então todo nível abaixo é uma **autoavaliação**, e nós a tornamos verificável:

- O `custom_components/smart_tv/quality_scale.yaml` lista todas as 54 regras
  como `done`, `todo` ou `exempt` com um comentário, no
  [formato documentado](https://contributors.home-assistant.io/core/quality-scale/quality-scale-file/).
  O hassfest valida esse arquivo só para as integrações do core (conferido no
  código-fonte da 2026.12.3), então nada garante o nosso além da revisão.
- O status de uma regra muda na mesma pull request que a torna verdadeira.
- O README declara o nível autoavaliado e aponta para o arquivo. O manifesto não
  leva a chave `quality_scale`.

### 17.1 Meta por marco

| Marco       | Nível autoavaliado                                                   | O que é acrescentado                                                                                                                                                                                                                                                                               |
| ----------- | -------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| M0          | nenhum                                                               | O arquivo existe, com todas as regras em `todo`. `brands` feita.                                                                                                                                                                                                                                   |
| M1 (v0.1.0) | **Bronze e Prata completos**; as três regras de Platina também valem | Todas as 20 regras Bronze e todas as 10 regras Prata, mais oito regras Ouro que saem mais baratas feitas de início do que adaptadas depois: dispositivos, diagnósticos, limitações conhecidas, traduções de entidades e de exceções, classe de dispositivo, categoria de entidade, reconfiguração. |
| M2          | Bronze e Prata mantidos                                              | `docs-configuration-parameters` passa a valer de verdade com as primeiras opções.                                                                                                                                                                                                                  |
| M3          | Bronze e Prata mantidos                                              | `entity-disabled-by-default` e `icon-translations`, junto com as entidades de configurações.                                                                                                                                                                                                       |
| M4          | Bronze e Prata mantidos                                              | Nada de novo; as regras de documentação são mantidas em dia.                                                                                                                                                                                                                                       |
| M5 (v1.0.0) | **Ouro e Platina completos**                                         | Descoberta, atualização de endereço pela descoberta, problemas de reparo, as seis regras de documentação restantes; duas isenções.                                                                                                                                                                 |

### 17.2 Todas as regras

Bronze:

| Regra                            | Como a atendemos                                                                                                                                                                    | Quando |
| -------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| `action-setup`                   | Isenta enquanto a integração não registra ações próprias ([13.1](#131-só-ações-padrão-até-o-m5)); feita se alguma for acrescentada.                                                 | M1     |
| `appropriate-polling`            | 10 s para o estado, 30 s para as configurações enquanto ligada, 60 s para a verificação em modo de espera. A TV muda por um controle remoto físico, então a sondagem não pode sair. | M1     |
| `brands`                         | Nosso próprio ícone e logotipo em `brand/`, claro e escuro.                                                                                                                         | M0     |
| `common-modules`                 | `coordinator.py`, `entity.py`.                                                                                                                                                      | M1     |
| `config-flow`                    | Configuração só pela interface; todo campo tem uma descrição.                                                                                                                       | M1     |
| `config-flow-test-coverage`      | 100% do fluxo, e todo caminho de erro termina em uma entrada criada.                                                                                                                | M1     |
| `dependency-transparency`        | Nenhum requisito.                                                                                                                                                                   | M1     |
| `docs-actions`                   | O README lista as ações padrão que funcionam e os limites delas.                                                                                                                    | M1     |
| `docs-conditions`                | Isenta: a integração não fornece condições.                                                                                                                                         | M1     |
| `docs-high-level-description`    | Introdução do README.                                                                                                                                                               | M1     |
| `docs-installation-instructions` | README: link do Marketplace, a configuração IP Remote da TV, o pop-up.                                                                                                              | M1     |
| `docs-removal-instructions`      | README: remover a entrada, depois remover o Home Assistant da lista de dispositivos da TV.                                                                                          | M1     |
| `docs-triggers`                  | Isenta: a integração não fornece gatilhos.                                                                                                                                          | M1     |
| `entity-event-setup`             | Os listeners são ligados em `async_added_to_hass` e removidos junto com a entidade.                                                                                                 | M1     |
| `entity-unique-id`               | O ID de dispositivo da TV mais a chave da entidade.                                                                                                                                 | M1     |
| `has-entity-name`                | Todas as entidades; as duas principais não têm nome próprio.                                                                                                                        | M1     |
| `runtime-data`                   | Um `entry.runtime_data` tipado.                                                                                                                                                     | M1     |
| `test-before-configure`          | O fluxo lê a TV e emparelha antes de criar a entrada.                                                                                                                               | M1     |
| `test-before-setup`              | O carregamento da entrada confere a TV e levanta a exceção certa; uma TV em modo de espera é um estado normal, não uma falha.                                                       | M1     |
| `unique-config-entry`            | O ID único é o ID de dispositivo da TV; uma segunda tentativa interrompe o fluxo e atualiza o endereço.                                                                             | M1     |

Prata:

| Regra                           | Como a atendemos                                                                                                                                                                     | Quando |
| ------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------ |
| `action-exceptions`             | `ServiceValidationError` e `HomeAssistantError`, traduzidos ([13.2](#132-erros)).                                                                                                    | M1     |
| `config-entry-unloading`        | O descarregamento fecha todas as conexões e tarefas; testado.                                                                                                                        | M1     |
| `docs-configuration-parameters` | Isenta no M1 (sem opções); feita com as primeiras opções.                                                                                                                            | M2     |
| `docs-installation-parameters`  | O README descreve o campo de endereço e o que a TV pergunta.                                                                                                                         | M1     |
| `entity-unavailable`            | Indisponível quando o Home Assistant não consegue agir (token rejeitado, configuração ilegível). Uma TV em modo de espera fica `off`, de propósito ([10.5](#105-estado-de-energia)). | M1     |
| `integration-owner`             | `codeowners` no manifesto.                                                                                                                                                           | M1     |
| `log-when-unavailable`          | Uma linha quando a TV para de responder, uma quando ela volta.                                                                                                                       | M1     |
| `parallel-updates`              | Definido em todas as plataformas.                                                                                                                                                    | M1     |
| `reauthentication-flow`         | Um token rejeitado inicia a reautenticação, que emparelha de novo.                                                                                                                   | M1     |
| `test-coverage`                 | Pelo menos 95% de cada módulo, com branches, exigido no CI.                                                                                                                          | M1     |

Ouro:

| Regra                        | Como a atendemos                                                                                                                                                                                                           | Quando |
| ---------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------ |
| `devices`                    | Um dispositivo por entrada, com modelo, ID do modelo, firmware e MAC.                                                                                                                                                      | M1     |
| `diagnostics`                | Mascarados, com um teste de que nenhum segredo aparece ([14.1](#141-diagnósticos-m1)).                                                                                                                                     | M1     |
| `discovery`                  | SSDP, zeroconf e DHCP.                                                                                                                                                                                                     | M5     |
| `discovery-update-info`      | Um endereço descoberto atualiza a entrada de uma TV conhecida.                                                                                                                                                             | M5     |
| `docs-data-update`           | README: o que é sondado, com que frequência, o que chega por push.                                                                                                                                                         | M5     |
| `docs-examples`              | README: automações para energia, entradas e modo de imagem.                                                                                                                                                                | M5     |
| `docs-known-limitations`     | README, desde a primeira release: modo de espera profundo, as configurações a que este modelo não responde, um controlador por vez, um emparelhamento por vez; o `docs/limitations.md` é o registro datado por trás disso. | M1     |
| `docs-supported-devices`     | README: modelos testados por nós, modelos relatados por usuários, o que não é suportado.                                                                                                                                   | M5     |
| `docs-supported-functions`   | README: todas as entidades e o que cada uma faz; mantido em dia desde o M1.                                                                                                                                                | M5     |
| `docs-troubleshooting`       | README: o pop-up não aparece, a TV não liga, falta uma configuração.                                                                                                                                                       | M5     |
| `docs-use-cases`             | README.                                                                                                                                                                                                                    | M5     |
| `dynamic-devices`            | Isenta: uma entrada é uma TV; nenhum dispositivo aparece depois.                                                                                                                                                           | M5     |
| `entity-category`            | Categoria de diagnóstico para o sensor de IP Control, de configuração para as configurações da TV.                                                                                                                         | M1     |
| `entity-device-class`        | `tv` para o reprodutor de mídia, `connectivity` para o sensor, `restart` para o botão.                                                                                                                                     | M1     |
| `entity-disabled-by-default` | Os números de imagem menos comuns e as configurações avançadas.                                                                                                                                                            | M3     |
| `entity-translations`        | Todos os nomes vêm de `translation_key`, em inglês e em português.                                                                                                                                                         | M1     |
| `exception-translations`     | Todas as mensagens de erro.                                                                                                                                                                                                | M1     |
| `icon-translations`          | `icons.json`.                                                                                                                                                                                                              | M3     |
| `reconfiguration-flow`       | Mudar o endereço, emparelhar de novo.                                                                                                                                                                                      | M1     |
| `repair-issues`              | Os problemas da [14.2](#142-reparos-m5).                                                                                                                                                                                   | M5     |
| `stale-devices`              | Isenta: o único dispositivo vai embora junto com a entrada dele.                                                                                                                                                           | M5     |

Platina:

| Regra               | Como a atendemos                                                             | Quando |
| ------------------- | ---------------------------------------------------------------------------- | ------ |
| `async-dependency`  | Não há dependência; os nossos clientes são asyncio desde a primeira linha.   | M1     |
| `inject-websession` | Os clientes recebem a sessão `aiohttp` do Home Assistant; nenhum cria a sua. | M1     |
| `strict-typing`     | mypy em modo estrito sobre a integração inteira, no CI desde o M0.           | M1     |

## 18. Marcos e pull requests

Regras para toda pull request:

- **Uma issue, uma pull request, um passo.** Cada linha abaixo vira uma issue
  cujo título é o título da linha. As pull requests só são empilhadas quando uma
  precisa da que está abaixo dela; dentro de um marco, as linhas estão em ordem
  de dependência.
- **O título é um Conventional Commit** e decide a release: `feat` lança uma
  minor, `fix` uma patch, todo o resto não lança nada
  ([16.5](#165-releases-e-versões)).
- **Critérios de aceitação comuns a todas**, que não são repetidos nas tabelas:
  1. `Lint` e `Test` estão verdes, e a cobertura de cada módulo continua em 95%
     ou mais.
  2. Toda string visível para o usuário está em `en.json` e em `pt-BR.json`.
  3. O `quality_scale.yaml`, o README e o `docs/manual-test-checklist.md` mudam
     na mesma pull request que o comportamento que descrevem.
  4. Nenhum identificador de uma TV real (UUID, MAC, número de série, token,
     endereço) aparece em lugar nenhum do diff. O teste de publicação garante
     isso do passo 0.2 em diante.
  5. Nada é copiado do fork nem dos upstreams dele
     ([seção 4](#4-licenciamento-e-regras-de-clean-room)).
  6. A integração carrega e todas as entidades existentes continuam funcionando:
     uma release pode vir depois de qualquer merge, em até um dia.
  7. Todo comportamento da TV de que o passo depende está em `docs/protocol.md`
     com o tipo de evidência (aceito, lido de volta, visto); o que não foi
     medido na Q70C é marcado como hipótese.
- **[TV]** marca um passo que mexe na TV real. Ele precisa do sinal verde do
  Rodrigo e de alguém diante da tela
  ([Q4](#20-perguntas-em-aberto-para-o-rodrigo)).

### 18.1 M0: fundações (sem release)

Antes da primeira pull request: as configurações da
[seção 16.7](#167-padrões-da-organização-e-onboarding) marcadas como "antes da
primeira pull request", e o primeiro commit.

| #   | Título                                                | O que contém                                                                                                                                                                                                                                                                                                                                         | Aceito quando                                                                                                                                                                                                                                                                                                                                           |
| --- | ----------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 0.1 | `chore: add tooling and conventions`                  | `.tool-versions`, `pyproject.toml`, `uv.lock`, as configurações do ruff e do mypy, `.pre-commit-config.yaml`, `.prettierrc`, `.prettierignore`, `.gitattributes`, `.gitignore`, `AGENTS.md`, `CLAUDE.md`, `.github/renovate.json`, `.github/dependabot.yaml`.                                                                                        | Em um clone limpo, `mise install` e `uv sync` dão certo, e `ruff check`, `ruff format --check`, `mypy` e `prettier --check` passam. O `AGENTS.md` traz os comandos, as convenções compartilhadas da organização, os pontos em que este repositório se afasta delas, a regra de clean room e as três regras de trabalho da [seção 16.1](#161-estrutura). |
| 0.2 | `ci: add lint and test workflows`                     | `lint.yaml`, `test.yaml` e a menor integração que os dois validadores aceitam: manifesto, um setup vazio, imagens em `brand/`, `hacs.json`, `quality_scale.yaml`, um teste de fumaça e o teste de publicação.                                                                                                                                        | Os dois workflows ficam verdes na pull request. Depois do merge: o ruleset `Default` e o CodeQL são ligados, e uma pull request com um teste falhando não pode ser mesclada.                                                                                                                                                                            |
| 0.3 | `ci: add project, dependabot and renovate workflows`  | `add-to-project.yaml`, `dependabot-auto-merge.yaml`, `renovate-command.yaml`. No `kanso-labs/renovate`, a pull request de uma linha que põe este repositório na lista.                                                                                                                                                                               | Uma issue nova aparece no projeto Smart TV. A próxima execução do Renovate cobre o repositório, e a primeira pull request minor ou patch dele é mesclada sozinha quando os checks passam.                                                                                                                                                               |
| 0.4 | `test: add the capture script`                        | `scripts/capture.py` com um cliente pequeno e próprio, só com a biblioteca padrão, escrito a partir da [seção 9](#9-fatos-de-protocolo-que-servem-de-base-para-a-implementação): leituras, a captura de energia guiada, o registro do certificado, os testes de escrita supervisionados; o sanitizador e os testes dele.                             | Os testes do sanitizador provam que nenhum UUID, MAC, número de série, token ou endereço sobrevive. O script pega o token de um arquivo fora do repositório e não consegue emparelhar a não ser que seja iniciado com uma opção explícita; um teste garante isso.                                                                                       |
| 0.5 | `docs: add protocol notes and fixtures from the Q70C` | **[TV]** A metade só de leitura do V17 é executada primeiro, depois V1, V2, V4 a V11, V15 e V18 a V22. O V3 e a segunda metade do V17 esperam pela [Q17](#20-perguntas-em-aberto-para-o-rodrigo). O `docs/protocol.md` registra cada resposta com a data, o firmware e o tipo de evidência. As capturas sanitizadas vão para `tests/fixtures/q70c/`. | Todo item necessário para o M1 tem uma resposta. **O V1 e o V17 têm resultados, e as decisões que eles implicam estão registradas por escrito** ([riscos R1 e R2](#19-riscos)). O Rodrigo leu o `docs/protocol.md`.                                                                                                                                     |

O script de captura não emparelha por padrão. Primeiro ele usa o token que a
integração em uso já tem, que o Rodrigo copia do armazenamento do Home Assistant
para um arquivo fora do repositório (a
[seção 18.7](#187-migração-a-partir-do-fork) diz onde ele está). Se esse token
funcionar a partir da máquina de desenvolvimento, o M0 não precisa de nenhum
pop-up na TV. Se a TV o rejeitar ali, o que significaria que um token fica preso
à máquina que emparelhou, as leituras têm de partir da máquina em que o Home
Assistant roda. É por isso que o script usa só a biblioteca padrão do Python;
como ele chega lá depende de como o Home Assistant do Rodrigo está instalado, o
que este plano não sabe. Um novo emparelhamento é o último recurso: uma vez, com
o Rodrigo diante da TV, e com a integração em uso emparelhada de novo depois, se
a TV a tiver desconectado.

### 18.2 M1: energia, estado, volume, entradas (v0.1.0)

| #    | Título                                            | O que contém                                                                                                                                                                                                          | Aceito quando                                                                                                                                                                                                                                                                                                                                                                         |
| ---- | ------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1.1  | `feat: add the REST client and the device models` | `samsung/errors.py`, `samsung/models.py`, `samsung/rest.py`.                                                                                                                                                          | A fixture da Q70C e três escritas à mão são interpretadas corretamente. Timeouts e respostas malformadas viram erros tipados. Um teste prova que nada em `samsung/` importa o Home Assistant.                                                                                                                                                                                         |
| 1.2  | `feat: add the IP Control client`                 | `samsung/ip_control.py`: uma requisição por vez, duas prioridades, leituras fundidas, o circuit breaker, emparelhamento, todos os códigos de erro, a impressão digital do certificado, as conferências das respostas. | A TV falsa reprova o teste em qualquer requisição sobreposta. Todo erro da [seção 9.3](#93-ip-control-porta-1516) está mapeado. Contra um servidor TLS em loopback, um certificado errado interrompe a requisição antes de o token ser escrito. O token não aparece em nenhuma linha de log nem em nenhum texto de exceção. Todos os tempos rodam com o relógio congelado.            |
| 1.3  | `feat: add the config flow with pairing`          | `config_flow.py`, carregamento e descarregamento com `runtime_data`, as primeiras traduções. Emparelhamento, ou um token existente; o certificado é lido primeiro.                                                    | O fluxo é coberto a 100%, incluindo todo erro e toda interrupção da [seção 11](#11-fluxo-de-configuração-opções-reconfiguração-reautenticação-descoberta). Adicionar a mesma TV de novo interrompe o fluxo e atualiza o endereço dela. Com um token digitado, a TV falsa não recebe nenhum `createAccessToken`.                                                                       |
| 1.4  | `feat: add the state coordinator and power state` | `coordinator.py`, `power.py`, `runtime.py`.                                                                                                                                                                           | Toda transição da máquina de estados de energia tem um teste. Uma TV em modo de espera não faz o carregamento falhar. Um falso "ligado" durante o modo de espera não é publicado. Comandos enviados por mais tempo do que um intervalo de sondagem não param a sondagem. O descarregamento não deixa nenhuma tarefa nem conexão. Ficar inacessível é registrado no log uma única vez. |
| 1.5  | `feat: add the media player`                      | Energia, volume, mudo, entradas; a entrada do dispositivo.                                                                                                                                                            | Snapshot da entidade e do dispositivo. Cada ação roda contra a TV falsa, incluindo as recusas. O ligar é testado com respostas tardias de modo de espera, com repetições e com a proteção contra repetição. O desligar nunca envia uma tecla de alternância. Um comando de volume para uma TV desligada não envia nada e levanta "A TV está desligada".                               |
| 1.6  | `feat: add the remote and the IP Control sensor`  | `remote.py` sobre as teclas do IP Control; `binary_sensor.py`.                                                                                                                                                        | O `send_command` respeita `num_repeats` e `delay_secs`. Uma tecla desconhecida levanta um erro traduzido que lista as teclas suportadas. O sensor desliga quando a porta recusa conexões.                                                                                                                                                                                             |
| 1.7  | `feat: add diagnostics`                           | `diagnostics.py`.                                                                                                                                                                                                     | Teste de snapshot, e o teste de que nenhum segredo da TV falsa aparece na saída. A entrada de outra integração para a mesma TV é listada pelo domínio.                                                                                                                                                                                                                                |
| 1.8  | `feat: add reauthentication and reconfigure`      | Os dois fluxos das seções 11.3 e 11.4.                                                                                                                                                                                | Um token rejeitado inicia a reautenticação sem descarregar a entrada, e emparelhar de novo restaura todas as entidades com os IDs delas. Um certificado que mudou interrompe todas as requisições e pede confirmação. A reconfiguração aceita a mesma TV em um endereço novo e recusa outra TV.                                                                                       |
| 1.9  | `docs: write the README`                          | Instalação, preparação da TV e os pré-requisitos dela, configuração, entidades, ações, limitações conhecidas, remoção, desenvolvimento; `docs/manual-test-checklist.md`; `docs/limitations.md`.                       | Toda regra Bronze e Prata está como `done` ou `exempt` no `quality_scale.yaml`.                                                                                                                                                                                                                                                                                                       |
| 1.10 | `ci: add release-please`                          | `release-please.yaml`, `release-please-config.json`, `.release-please-manifest.json`, o override do `.prettierrc` para o manifesto.                                                                                   | **[TV]** Antes do merge, as partes do M1 do checklist manual passam na Q70C com a integração copiada à mão para o Home Assistant. Depois dele: a pull request de release propõe a v0.1.0, a execução diária a mescla, a tag existe, e o Marketplace a instala a partir do link.                                                                                                       |

O M1 está concluído quando a v0.1.0 está instalada no Home Assistant do Rodrigo
pelo Marketplace e ligou a TV depois de uma noite em modo de espera.

### 18.3 M2: o controle remoto completo e os aplicativos

Começa com o spike V12 **[TV]**.

| #   | Título                                      | O que contém                                                                                                                                      | Aceito quando                                                                                                                                                                    |
| --- | ------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2.1 | `feat: add the remote channel client`       | `samsung/remote_channel.py`: conexão, token, pings, reconexão com back-off.                                                                       | Testado contra um WebSocket roteirizado. **Nenhuma conexão é tentada enquanto a TV está em modo de espera** (um teste garante isso): em algumas TVs, abrir este canal liga a TV. |
| 2.2 | `feat: pair the remote channel`             | Um segundo passo opcional no fluxo de configuração, e "emparelhar o canal do controle remoto" na reconfiguração, para as entradas que já existem. | A cobertura do fluxo continua em 100%. Recusar deixa uma entrada que funciona, com o controle remoto do M1.                                                                      |
| 2.3 | `feat: send every remote key`               | Qualquer código `KEY_*`, `hold_secs`, `delay_secs`; recorre às teclas do IP Control quando o canal não está emparelhado.                          | **[TV]** Os itens de controle remoto do M2 no checklist.                                                                                                                         |
| 2.4 | `feat: list and launch apps`                | Aplicativos instalados, abertura, o aplicativo em execução (`app_id`, `app_name`), `play_media` para um aplicativo.                               | A conferência do aplicativo em execução fica dentro de um orçamento fixo de requisições por ciclo, garantido por um teste.                                                       |
| 2.5 | `feat: choose which apps appear as sources` | O fluxo de opções, com recarregamento a cada mudança.                                                                                             | As opções são testadas e descritas no README; `docs-configuration-parameters` está como `done`.                                                                                  |
| 2.6 | `feat: add playback keys`                   | Reproduzir, pausar, parar, próxima, anterior, oferecidas só enquanto um aplicativo está em execução.                                              | Os recursos suportados mudam com o estado no snapshot.                                                                                                                           |

### 18.4 M3: configurações de imagem e som

Parte do resultado do V5, que é executado no M0 junto com o V4 ao V11 (passo
[0.5](#181-m0-fundações-sem-release)). O V5 não é executado de novo aqui.

| #   | Título                                        | O que contém                                                                                                                   | Aceito quando                                                                                                                                                                 |
| --- | --------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------ | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 3.1 | `feat: learn which settings the TV supports`  | `capabilities.py`, `store.py`.                                                                                                 | Os três estados e as únicas transições entre eles são testados. Uma mudança de firmware apaga o que foi aprendido. O arquivo guardado tem uma versão e um teste de migração.  |
| 3.2 | `feat: add the picture mode select`           | O coordenador de configurações (30 s, só enquanto a TV está ligada); a entidade é criada na primeira vez em que a TV responde. | Um modo alterado na TV aparece dentro de um ciclo. Uma TV que nunca responde não ganha entidade.                                                                              |
| 3.3 | `feat: add backlight and the picture numbers` | Luz de fundo, contraste, brilho, nitidez, cor, matiz.                                                                          | Depois de uma mudança de modo de imagem, os números são lidos de novo quando a TV se estabiliza. Uma escrita recusada levanta um erro traduzido, e o valor antigo é mostrado. |
| 3.4 | `feat: add the expert picture settings`       | Os interruptores e seletores da [seção 12.3](#123-lista-de-entidades), desabilitados por padrão.                               | Cada um só aparece se a TV respondeu a ele. Na fixture da Q70C, as configurações a que este modelo não responde estão ausentes.                                               |
| 3.5 | `feat: add sound output and sound mode`       | O seletor de saída de som; `select_sound_mode` onde a TV o suporta.                                                            | O volume absoluto não é oferecido enquanto a saída é externa, se o V7 mostrar que a TV o recusa.                                                                              |
| 3.6 | `feat: add the restart button`                | `button.py`.                                                                                                                   | A máquina de estados de energia acompanha um reinício sem informar a TV como inacessível.                                                                                     |

### 18.5 M4: o canal de configurações rápidas

Começa com o spike V13 **[TV]**, que decide se este marco chega a acontecer
nesta TV: se o canal não oferecer modo de som e modo de jogo na Q70C, o M4
encolhe para os nomes das entradas e os ícones dos aplicativos.

| #   | Título                                | O que contém                                                                                          | Aceito quando                                                                                                |
| --- | ------------------------------------- | ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| 4.1 | `feat: add the quick settings client` | `samsung/quick_settings.py`.                                                                          | Testado contra um WebSocket roteirizado; nunca conectado em modo de espera.                                  |
| 4.2 | `feat: name inputs as the TV does`    | Os nomes que a própria TV dá às entradas; uma opção para esconder entradas.                           | Uma entrada renomeada na TV mostra o nome novo; os IDs únicos e a fonte selecionada sobrevivem à renomeação. |
| 4.3 | `feat: show app tiles and icons`      | Os aplicativos da tela inicial com os ícones deles.                                                   | O reprodutor de mídia mostra o ícone do aplicativo em execução; nada é baixado da internet.                  |
| 4.4 | `feat: add sound mode and game mode`  | A partir das layers das configurações rápidas.                                                        | **[TV]** Os itens do M4 no checklist.                                                                        |
| 4.5 | `feat: follow changes the TV pushes`  | As mudanças enviadas por push atualizam o estado na hora; a sondagem continua como rede de segurança. | Uma mudança enviada por push chega à entidade sem esperar por uma sondagem, com o relógio congelado.         |

### 18.6 M5: descoberta, reparos, documentação, v1.0.0

Começa com o spike V14 **[TV]**.

| #   | Título                                       | O que contém                                                                                                                                                      | Aceito quando                                                                                                                                                                   |
| --- | -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 5.1 | `feat: discover TVs on the network`          | Matchers de SSDP, zeroconf e DHCP; um passo de confirmação; atualizações de endereço para TVs conhecidas; o anúncio SSDP da TV como pista para verificar na hora. | Uma TV descoberta que já está configurada só atualiza o endereço dela. Uma TV que não é um modelo Tizen com IP Control não é oferecida. Um anúncio sozinho nunca muda o estado. |
| 5.2 | `feat: raise repair issues`                  | Os problemas da [seção 14.2](#142-reparos-m5).                                                                                                                    | Cada problema aparece na condição dele e some quando ela deixa de existir, com o relógio congelado; cada um é vinculado à entrada dele.                                         |
| 5.3 | `feat: add icons and review entity defaults` | `icons.json`; uma revisão das categorias, das classes de dispositivo e do que fica habilitado por padrão.                                                         | Snapshot da entrada de registro de todas as entidades.                                                                                                                          |
| 5.4 | `docs: complete the documentation`           | Casos de uso, exemplos, dispositivos suportados, funções suportadas, como os dados são atualizados, solução de problemas.                                         | Toda regra da escala está como `done` ou `exempt`.                                                                                                                              |
| 5.5 | `chore: release 1.0.0`                       | `release-as` na configuração do release-please.                                                                                                                   | **[TV]** O checklist manual inteiro passa. A v1.0.0 recebe a tag. A pull request seguinte remove o `release-as`.                                                                |

Depois da v1.0.0: a listagem no catálogo
([Q13](#20-perguntas-em-aberto-para-o-rodrigo)) e as páginas no site de
documentação da organização ([Q15](#20-perguntas-em-aberto-para-o-rodrigo)).

### 18.7 Migração a partir do fork

O fork é o que liga a TV hoje, então ele fica onde está até a nossa integração
ter provado a mesma coisa.

**Enquanto o M1 é construído:**

1. A nossa integração é testada na TV real com **a entrada do fork desabilitada
   enquanto durar o teste**. A TV aceita uma conversa de IP Control por vez, e
   dois controladores sondando a TV derrubam as conexões um do outro
   ([risco R4](#19-riscos)).
2. O nosso dispositivo leva um nome temporário, como "TV teste", para que as
   entidades dele não colidam com as do fork: `media_player.tv_teste`.
3. **A nossa entrada é configurada com o próprio token do fork**, digitado no
   passo de emparelhamento. Nenhum pop-up aparece e o fork não é desconectado:
   quando a entrada dele é habilitada de novo depois do teste, ela funciona como
   antes. O token está no `.storage/core.config_entries` do Home Assistant, nos
   dados da entrada cujo domínio é `samsungtv_smart`, em `ip_control_token`. Ele
   é digitado no fluxo e nunca é escrito neste repositório, em uma issue ou em
   um chat.
4. Se o Rodrigo preferir um emparelhamento próprio nosso
   ([Q17](#20-perguntas-em-aberto-para-o-rodrigo)), ou se o item V17 mostrar que
   esta TV guarda vários tokens, emparelhamos normalmente. Em uma TV que guarda
   um token só, isso desconecta o fork, e o fork então precisa que o passo de
   emparelhamento dele seja executado de novo (um pop-up) antes de conseguir
   ligar a TV.

**A virada, depois que a v0.1.0 tiver passado pelo checklist:**

1. Listar o que usa o fork hoje: procurar nas automações, nos scripts e nos
   dashboards por `media_player.tv`, `remote.tv` e pelas ações próprias do fork
   (`samsungtv_smart.`). As automações "Luzes da TV" são as conhecidas.
2. Remover a entrada de configuração do fork. Desabilitar não basta: as
   entidades dele mantêm os IDs enquanto a entrada existe.
3. Renomear o nosso dispositivo para "TV" e usar a opção da página do
   dispositivo para recriar os IDs de entidade. As duas entidades principais
   passam a ser `media_player.tv` e `remote.tv`. Remover a nossa entrada e
   adicionar a TV de novo com o nome "TV" dá o mesmo resultado, ao custo de mais
   um pop-up na TV.
4. Conferir os IDs com a tabela da
   [seção 12.2](#122-a-convenção-do-rodrigo-e-como-o-home-assistant-202612-monta-os-ids-de-entidade),
   em particular que nenhum nome de área foi colocado na frente.
5. Rodar as automações uma vez em cada sentido.
6. O histórico continua: o recorder o indexa pelo ID da entidade.

**Voltar atrás** é o inverso: desabilitar a nossa entrada e adicionar o fork de
novo. Com um token compartilhado, o fork funciona na hora. Com um emparelhamento
próprio nosso em uma TV que guarda um token só, o IP Control do fork precisa ser
emparelhado de novo, com a TV ligada e alguém diante dela; até isso ser feito,
nada consegue ligar a TV a partir do Home Assistant, então voltar atrás não é
algo para fazer à noite. O download do fork só é removido do Marketplace depois
de uma semana sem problemas.

**O que muda no dia da virada.** A v0.1.0 não tem lista de aplicativos nem
configurações de imagem ou de som, e tem um controle remoto limitado às teclas
que o IP Control conhece; isso tudo chega com o M2 e o M3. Fazer a virada na
v0.1.0 ou esperar é a [Q9](#20-perguntas-em-aberto-para-o-rodrigo).

### 18.8 Depois da v1.0.0

Não planejado em detalhe; cada item precisa que alguém peça:

- Wake-on-LAN como um segundo jeito de ligar, para as TVs que ele de fato
  desperta.
- Um gancho que executa uma ação do próprio usuário para ligar a TV, para as TVs
  que dormem fundo demais.
- Volume por UPnP para TVs sem IP Control.
- A porta 1515 e o TLS mais fraco dos modelos até 2019.
- Canais do sintonizador ([Q10](#20-perguntas-em-aberto-para-o-rodrigo)).
- Abrir uma URL no navegador da TV; deep links para dentro de aplicativos;
  digitar texto.
- Um navegador de mídia para aplicativos e entradas.
- Mais configurações rápidas.

## 19. Riscos

**O R1 é o que pode mudar o plano**, então ele vem com um parágrafo próprio; os
outros estão na tabela.

**R1. A TV pode parar de escutar na porta 1516 depois de um tempo em modo de
espera.** O
[worksheet de IP Control](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
da própria Samsung diz que, cerca de um minuto depois de desligada, a TV "will
go offline and will no longer accept IP commands", e que então é preciso usar
Wake-on-LAN. A observação de hoje na Q70C é o oposto: a porta 1516 responde em
modo de espera e o `powerOn` funciona. Mas hoje o fork sonda essa porta a cada
dez segundos, e essa sondagem pode ser o que mantém a porta aberta. Se a porta
de fato fechar, esta TV não tem caminho de volta pela rede: Wake-on-LAN, DIAL e
HDMI-CEC não a despertam.

O levantamento das outras integrações reduz esse risco sem eliminá-lo
([seção 6.3](#63-fatos-que-mais-de-um-projeto-relata)). O autor da pull request
para a biblioteca do core relata que habilitar o IP Remote mantém o adaptador de
rede de um aparelho de 2023 acordado de vez, o que também é o motivo de o
Wake-on-LAN parar de funcionar; outro projeto vê a porta 1516 aberta em modo de
espera em um aparelho de 2025; e, entre as Frames, o modelo de 2022 responde em
modo de espera e o de 2021 não. A Q70C é um modelo de 2023 com o IP Remote
habilitado. Então:

- **O V1 roda primeiro**, antes de qualquer código da integração: modo de espera
  por um minuto, dez minutos, uma hora e uma noite, uma vez sem nada sondando a
  TV e outra com uma sondagem a cada minuto.
- Se a porta fica aberta sozinha: nada muda.
- Se ela só fica aberta enquanto é sondada: a verificação em modo de espera da
  [seção 10.5](#105-estado-de-energia) vira um keep-alive deliberado, o
  intervalo dela é definido a partir do resultado do V1, e o README diz isso. O
  V16 mede quanto isso custa em consumo no modo de espera.
- Se ela fecha de qualquer jeito: o M1 ainda entrega estado, volume e entradas,
  o problema de reparo `sleeps_too_deep` explica o limite, e o gancho para uma
  ação externa de ligar passa de "depois da v1.0.0" para o M1. Os jeitos de
  ligar uma TV por hardware são então os do próprio core: `samsung_exlink` pela
  porta serial da TV, que, segundo a documentação dessa integração, a série Q70
  e as superiores têm, e que aceita um comando de ligar em modo de espera, ou
  `samsung_infrared` ([seção 6.1](#61-comparação)).

| #   | Risco                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                    | Probabilidade                          | Efeito se acontecer                                                                                                                                                                                                                                                                                                    | O que fazemos                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                  |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | -------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R2  | **O emparelhamento é frágil, e pode ser exclusivo.** Quatro projetos relatam TVs que guardam um único token de IP Control, de modo que cada novo emparelhamento desconecta o controlador anterior. As notas do fork acrescentam que um token fica preso ao endereço MAC do controlador e que duas negativas podem bloquear um controlador.                                                                                                                                                                               | Alta até o V17 ser executado           | Emparelhar a nossa integração ou o script de captura desconecta o fork, e então nada consegue ligar a TV a partir do Home Assistant até o fork ser emparelhado de novo. Uma placa de rede nova ou um Home Assistant que mudou de máquina precisa de um novo emparelhamento; no pior caso, um pop-up que nunca aparece. | O V17 mede isso primeiro, só lendo. Até se saber, nada emparelha: o script de captura e a nossa entrada de teste usam o token do fork ([18.7](#187-migração-a-partir-do-fork)). Um emparelhamento é sempre iniciado por uma pessoa diante da TV, e nunca antes de uma noite fora de casa. A reautenticação está no M1; o fluxo diz qual é a outra integração e o que o emparelhamento custa. O V3 cobre o resto sem provocar os casos de bloqueio.                                                                                             |
| R3  | **O protocolo não é documentado e pertence à Samsung.** O IP Control é publicado para parceiros de sistemas de controle; os dois canais WebSocket não são publicados de forma nenhuma.                                                                                                                                                                                                                                                                                                                                   | Média                                  | Uma atualização de firmware remove ou muda um método.                                                                                                                                                                                                                                                                  | As capacidades são aprendidas por TV e apagadas em uma mudança de firmware. Respostas desconhecidas degradam uma entidade, não a entrada. Os diagnósticos levam as respostas brutas. As fixtures têm data e levam a versão do firmware.                                                                                                                                                                                                                                                                                                        |
| R4  | **Uma conversa por vez na porta 1516**, e duas integrações falando com a mesma TV.                                                                                                                                                                                                                                                                                                                                                                                                                                       | Alta enquanto as duas estão instaladas | Conexões derrubadas, falsos estados "desligado", comandos que falham.                                                                                                                                                                                                                                                  | O nosso cliente envia uma requisição por vez, o que a TV falsa garante. A entrada do fork fica desabilitada durante os nossos testes e é removida na virada ([18.7](#187-migração-a-partir-do-fork)). Um token compartilhado não muda isso: ele permite que qualquer uma das duas funcione, não as duas ao mesmo tempo. Os diagnósticos dizem qual é a outra integração.                                                                                                                                                                       |
| R5  | **O canal do controle remoto pergunta de novo.** O M2 precisa de um segundo emparelhamento, na porta 8002, com um pop-up próprio.                                                                                                                                                                                                                                                                                                                                                                                        | Certa                                  | Mais um pop-up para o Rodrigo; um pop-up negado pode precisar ser limpo na TV.                                                                                                                                                                                                                                         | O passo é opcional e explicado. Sem ele, o controle remoto do M1 continua funcionando.                                                                                                                                                                                                                                                                                                                                                                                                                                                         |
| R6  | **O Home Assistant muda rápido.** Só 2026 trocou a biblioteca de validação, o tipo das informações de dispositivo e várias APIs de fluxo ([seção 10.10](#1010-acompanhando-as-mudanças-da-plataforma-em-2026)).                                                                                                                                                                                                                                                                                                          | Alta                                   | Uma release mensal quebra a integração.                                                                                                                                                                                                                                                                                | Versões fixadas com exatidão, movidas pelo Renovate em uma única pull request "Home Assistant" que só é mesclada quando os testes passam. Os testes passam por interfaces públicas. O `hacs.json` declara a versão mínima.                                                                                                                                                                                                                                                                                                                     |
| R7  | **A descoberta pode colidir com a `samsungtv` do core**, que descobre as mesmas TVs, e a descoberta para integrações personalizadas é um caminho menos trilhado.                                                                                                                                                                                                                                                                                                                                                         | Média                                  | Dois cartões de descoberta para uma TV, ou nenhum para a nossa.                                                                                                                                                                                                                                                        | A descoberta fica por último (M5) e começa com o spike V14. A configuração pelo endereço sempre funciona.                                                                                                                                                                                                                                                                                                                                                                                                                                      |
| R8  | **Os IDs de entidade são montados pelo Home Assistant**, a partir de partes que a instalação escolhe, no idioma do servidor.                                                                                                                                                                                                                                                                                                                                                                                             | Média                                  | Um ID com uma área na frente, ou com um `_2`, quebra uma automação.                                                                                                                                                                                                                                                    | A ordem de migração da [18.7](#187-migração-a-partir-do-fork), o checklist e a [Q9](#20-perguntas-em-aberto-para-o-rodrigo). A integração nunca depende de um ID de entidade.                                                                                                                                                                                                                                                                                                                                                                  |
| R9  | **O canal de configurações rápidas foi decifrado por outras pessoas a partir de observação**, e alguns dos rótulos dele estão no idioma da TV.                                                                                                                                                                                                                                                                                                                                                                           | Média                                  | O M4 entrega menos do que o esperado nesta TV.                                                                                                                                                                                                                                                                         | O M4 começa com o V13 e é dimensionado pelo resultado dele. As opções são casadas pelas chaves estáveis da TV onde elas existem, nunca por um rótulo traduzido.                                                                                                                                                                                                                                                                                                                                                                                |
| R10 | **Contaminação de licença.** O fork mistura arquivos Apache-2.0 e LGPL, e quem implementa o tem a um clique de distância.                                                                                                                                                                                                                                                                                                                                                                                                | Baixa                                  | A nossa licença MIT não valeria para código copiado.                                                                                                                                                                                                                                                                   | As regras da [seção 4](#4-licenciamento-e-regras-de-clean-room), declaradas no `AGENTS.md`: escrever a partir deste plano e do `docs/protocol.md`, não abrir o fork enquanto se escreve. As fixtures são capturas nossas.                                                                                                                                                                                                                                                                                                                      |
| R11 | **Segurança.** O certificado da TV é autoassinado, então nenhuma autoridade responde por ele; os tokens ficam no armazenamento do Home Assistant em texto puro, como os de toda integração; os diagnósticos são compartilhados em issues públicas.                                                                                                                                                                                                                                                                       | Baixa                                  | Um aparelho na LAN poderia se passar pela TV e coletar o token, que liga e desliga a TV; um token poderia vazar em um relato de bug.                                                                                                                                                                                   | O certificado é fixado no emparelhamento e o token não é enviado a nenhum outro ([10.3](#103-clientes-de-protocolo)); um certificado que mudou pede confirmação. Se o V21 mostrar que a TV troca de certificado sozinha, a fixação é abandonada, o README diz isso, e um alerta do CodeQL sobre verificação de certificado é dispensado com esse motivo. Só LAN, nunca uma nuvem. Mascaramento com um teste que falha diante de qualquer segredo. O teste de publicação e a varredura de segredos com proteção no push protegem o repositório. |
| R12 | **O onboarding na organização fica pela metade.**                                                                                                                                                                                                                                                                                                                                                                                                                                                                        | Baixa                                  | Merges sem checks obrigatórios; versões fixadas que nunca se movem; issues em nenhum quadro.                                                                                                                                                                                                                           | A lista da [16.7](#167-padrões-da-organização-e-onboarding) faz parte dos critérios de aceitação do M0.                                                                                                                                                                                                                                                                                                                                                                                                                                        |
| R13 | **Inchaço de escopo.** O fork tem 38.500 linhas porque disse sim para tudo.                                                                                                                                                                                                                                                                                                                                                                                                                                              | Média                                  | A integração deixa de ser pequena o bastante para ser mantida correta.                                                                                                                                                                                                                                                 | O inventário da [seção 7](#7-inventário-de-recursos-do-fork-manter-depois-descartar) é o escopo. Um item "depois" só entra com um usuário que precise dele e uma TV em que testá-lo.                                                                                                                                                                                                                                                                                                                                                           |
| R14 | **Todo `feat` mesclado é lançado em até um dia**, e o Marketplace então o oferece à instância instalada.                                                                                                                                                                                                                                                                                                                                                                                                                 | Certa                                  | Um passo pela metade chegaria ao Home Assistant do Rodrigo.                                                                                                                                                                                                                                                            | Critério comum 6: toda pull request deixa uma integração que funciona. Os passos que mexem na TV passam pelos itens deles no checklist antes do merge.                                                                                                                                                                                                                                                                                                                                                                                         |
| R15 | **A integração do próprio core ganha IP Control.** Uma pull request que acrescenta um cliente de IP Control à biblioteca que o core usa está aberta desde 2026-11-19; o autor dela diz que o code owner da `samsungtv` do core concordou em incorporá-la, e mantém um branch do Home Assistant para isso ([seção 6.2](#62-as-ideias-e-onde-elas-entram-neste-plano)).                                                                                                                                                    | Média, dentro de um ano                | O core poderia então ligar esta TV e selecionar as entradas dela, que é o motivo de esta integração começar. As configurações de imagem e de som, as configurações rápidas e o desenho de cliente único continuariam sendo só nossos.                                                                                  | Nada muda para o M0 e o M1: o Rodrigo precisa do controle de energia hoje, nenhuma pull request chegou ao core, e as capturas e as notas de protocolo do M0 são úteis de qualquer jeito. Olhamos de novo antes de o M3 começar ([Q18](#20-perguntas-em-aberto-para-o-rodrigo)). Migrar para o core mais tarde seria uma virada comum, como a do fork.                                                                                                                                                                                          |
| R16 | **Um falso "ligado" em modo de espera.** As TVs fazem coisas sozinhas em modo de espera, e os sinais delas discordam em torno de um despertar: o LocalThings mediu uma QE85QN95A que responde à rede por 15 a 18 segundos a cada cinco minutos em modo de espera, e as notas de NickWaterton descrevem uma Frame cujo canal de arte continua dizendo "on" em modo de espera e outra que recusa o IP Control por até um minuto depois de despertar. Não se sabe se a Q70C chega a informar "ligada" com a tela desligada. | Desconhecida                           | O reprodutor de mídia mostraria `on` no meio da noite, e as automações "Luzes da TV" acenderiam as luzes.                                                                                                                                                                                                              | O V22 mede isso durante a noite do V1. Uma mudança que não provocamos só é publicada depois de uma segunda verificação em que o REST e o IP Control dizem, os dois, ligada ([10.5](#105-estado-de-energia)). O checklist tem uma noite em modo de espera sem nenhum "ligado" no histórico. Se os dois sinais puderem errar juntos, a janela de confirmação é alongada a partir da medição.                                                                                                                                                     |

## 20. Perguntas em aberto para o Rodrigo

Cada uma tem uma recomendação. A Q1, a Q2 e a Q4 bloqueiam a primeira pull
request. A Q17 bloqueia o primeiro passo que fala com a TV. A Q17 e a Q18 foram
acrescentadas pelo levantamento das outras integrações.

**Decidido em 2026-12-22.** O Rodrigo aprovou este plano em 2026-12-22 com todas
as recomendações como estão escritas. As respostas ficam registradas aqui; as
perguntas abaixo são mantidas como foram feitas.

- **Q1:** o domínio `smart_tv`, com o nome "Smart TV".
- **Q2:** o repositório entra na organização com as configurações do
  `home-assistant-robot-vacuum-map`. O agente prepara a lista e a pull request
  para o `kanso-labs/renovate`; o Rodrigo aplica o que precisa de um owner.
- **Q3:** MIT.
- **Q4:** testes supervisionados na TV real como na
  [seção 15.5](#155-lista-de-verificações-ao-vivo-na-q70c), incluindo uma
  noite com a entrada do fork desabilitada.
- **Q5:** nossos próprios clientes de protocolo.
- **Q6:** `pytest-homeassistant`.
- **Q7:** mypy em modo strict, pre-commit e `ruff format`.
- **Q8:** a versão mínima do Home Assistant é a 2026.12.0.
- **Q9:** a troca acontece na v0.1.0.
- **Q10:** sem canais do sintonizador.
- **Q11:** o controle remoto do M1 basta.
- **Q12:** os padrões como recomendados.
- **Q13:** o code owner como no `home-assistant-robot-vacuum-map`
  (`@rodrigoscna`); o catálogo do Marketplace um mês depois da v1.0.0.
- **Q14:** nenhuma outra TV.
- **Q15:** só o README até a v1.0.0.
- **Q16:** manter a ordem, com o spike V13 durante o M2.
- **Q17:** reusar o token de IP Control do fork (opção A), copiado por SSH do
  armazenamento do Home Assistant sem imprimi-lo.
- **Q18:** continuar até o fim do M1 mesmo se o core ganhar IP Control, e olhar
  de novo antes do M3.

**Q1. O domínio e o nome da integração.** O domínio está no ID único de toda
entidade, no nome da pasta e no link do Marketplace; ele não pode mudar depois
da primeira release.

- Opções: `smart_tv` com o nome "Smart TV"; `samsung_smart_tv` com "Samsung
  Smart TV"; outra coisa.
- `smart_tv` segue o padrão da organização (`home-assistant-robot-vacuum-map` é
  `robot_vacuum_map`, "Robot Vacuum Map"). Está livre no core, cujos domínios da
  Samsung são `samsung`, `samsung_exlink`, `samsung_infrared` e `samsungtv`, e
  livre entre as 6.688 integrações do catálogo do Marketplace em 2026-12-22.
  Também deixa a porta aberta para outras marcas e mantém uma marca registrada
  fora do nosso nome.
- **Recomendação: `smart_tv` e "Smart TV".**

**Q2. O onboarding do repositório na organização.** O repositório chegou com os
padrões do GitHub ([16.7](#167-padrões-da-organização-e-onboarding)).

- Quem aplica as configurações, o ruleset `Default` e o CodeQL: o Rodrigo, ou a
  conta de agente, se ela tiver o papel de admin?
- Um projeto "Smart TV" é desejado, como cada um dos outros produtos tem, e ele
  é público como os deles?
- **Recomendação:** sim para os dois, com as configurações do precedente
  copiadas uma a uma; o agente prepara a lista exata e a pull request de uma
  linha para o `kanso-labs/renovate`, e o Rodrigo aplica o que precisa de um
  owner.

**Q3. A licença.** **Recomendação: MIT**, o `LICENSE.md` da organização byte a
byte. É o que todo repositório da `kanso-labs` tem, e uma obra escrita do zero
não tem outro titular de direitos autorais a citar. Isto é mais uma confirmação
do que uma pergunta.

**Q4. Testes supervisionados na TV real.** O briefing permitiu uma leitura das
informações REST e mais nada. O plano precisa de mais, sempre com alguém diante
da TV:

- ler a TV com o token que o fork já tem e, só se a
  [Q17](#20-perguntas-em-aberto-para-o-rodrigo) disser que sim, emparelhar um
  novo controlador, com um pop-up para aceitar. Em uma TV que guarda um token
  só, esse emparelhamento desconecta o fork até ele ser emparelhado de novo;
- desligar e ligar a TV algumas vezes;
- **uma noite com a entrada do fork desabilitada**, para o V1, durante a qual as
  automações "Luzes da TV" não rodam;
- ler e, no M3, escrever configurações de imagem.
- **Recomendação:** aprovar a lista da
  [seção 15.5](#155-lista-de-verificações-ao-vivo-na-q70c) como está escrita: a
  metade só de leitura do V17 primeiro, depois o V1 na primeira noite
  conveniente, os dois antes de qualquer código da integração ser escrito.

**Q5. Clientes de protocolo próprios, ou a biblioteca `samsungtvws`?**

- A biblioteca é o que o core usa para o canal do controle remoto. Ela não tem
  um cliente de IP Control lançado (uma pull request aberta acrescenta um), é
  LGPL-3.0, e o ritmo de releases dela não é o nosso.
- Os nossos clientes têm algumas centenas de linhas cada, são asyncio desde o
  início, têm a regra de uma requisição por vez e o mapeamento de erros de que
  este plano precisa, e deixam o manifesto sem requisitos.
- **Recomendação: os nossos**, como a [seção 10.3](#103-clientes-de-protocolo)
  descreve.

**Q6. O pacote de testes.** O briefing cita o
`pytest-homeassistant-custom-component`. O Home Assistant agora publica o
próprio harness de testes, o `pytest-homeassistant`, com a mesma versão da
release contra a qual ele testa; o pacote da comunidade parou no Home Assistant
2026.10, e os dois não podem ser instalados juntos. O precedente já usa o
oficial. **Recomendação: `pytest-homeassistant`.**

**Q7. Três acréscimos às ferramentas do precedente:** mypy em modo estrito,
pre-commit e `ruff format`. O briefing pede os dois primeiros; o terceiro está
ali porque, ao contrário do precedente, nenhum upstream dita a nossa formatação.
**Recomendação: os três**, com o CI chamando as ferramentas diretamente e o
pre-commit espelhando-as localmente.

**Q8. A versão mínima do Home Assistant.** **Recomendação: 2026.12.0**, no
`hacs.json`. É o que o Rodrigo usa, o plano usa APIs que chegaram ao longo de
2026, e não há uma base instalada com a qual manter compatibilidade. Ela só sobe
quando uma API nova for necessária.

**Q9. A virada a partir do fork, e os IDs de entidade.**

- Quando: na v0.1.0, que tem energia, estado, volume, mudo e entradas, mas não
  tem aplicativos nem configurações de imagem; ou mais tarde, no fim do M2 ou do
  M3.
- A instalação do Rodrigo já monta os IDs de entidade só a partir dos nomes do
  dispositivo e da entidade, ou usa o padrão do Home Assistant, que põe a área
  na frente?
- **Recomendação:** fazer a virada na v0.1.0 se o que é usado todo dia é
  energia, volume e entradas, que é do que as automações precisam; caso
  contrário, manter o fork até a peça que falta ser lançada e testar a nossa ao
  lado dele, com o nome temporário. Nos dois casos, seguir a ordem da
  [seção 18.7](#187-migração-a-partir-do-fork). Diga-nos quais recursos do fork
  estão em uso de verdade. Com um token compartilhado
  ([Q17](#20-perguntas-em-aberto-para-o-rodrigo)), a virada pode ser
  experimentada e desfeita sem ninguém tocar na TV.

**Q10. O sintonizador.** O fork lista e troca canais de TV aberta. O
sintonizador da própria TV chega a ser usado? **Recomendação: presumir que
não**, e deixar os canais de fora até alguém pedir.

**Q11. O controle remoto do M1 basta por um tempo?** No M1, o `remote.tv` envia
só as teclas que o IP Control conhece (energia, volume, navegação, home, voltar,
entrada e mais algumas). Todas as outras teclas chegam com o segundo
emparelhamento, no M2. **Recomendação: sim**, lançar o M1 sem o segundo
emparelhamento.

**Q12. O que vem habilitado por padrão.**

- Modo de imagem e luz de fundo habilitados; os outros números de imagem e todas
  as configurações avançadas desabilitados até serem habilitados pelo usuário.
  **Recomendado.**
- O sensor de conectividade "Controle IP": de diagnóstico, habilitado, porque o
  histórico dele é a evidência para o R1. **Recomendado.**
- Aplicativos como itens da lista de fontes, limitados aos escolhidos nas
  opções. **Recomendado.**

**Q13. O code owner, e o catálogo.**

- O `codeowners` do manifesto: `@rodrigoscna`, como no manifesto do precedente,
  ou outra conta.
- A listagem no catálogo do Marketplace precisa de uma pull request para
  `hacs/default` a partir de uma conta pessoal, e traz usuários, issues e
  suporte para TVs que não temos.
- **Recomendação:** `@rodrigoscna`; decidir sobre o catálogo depois que a v1.0.0
  tiver rodado por um mês em casa. Até lá, a integração é instalada pelo link
  dela.

**Q14. Outras TVs.** Existe outra TV Samsung em casa, ou uma Frame, que deveria
moldar o desenho agora? **Recomendação: presumir que não.** O desenho separa os
modelos pelas capacidades aprendidas, e o Modo Arte fica de fora.

**Q15. Onde fica a documentação.** O README é para onde o manifesto aponta e o
que o Marketplace mostra. O robot vacuum map também tem páginas em
docs.kansolabs.org, e o formulário de relato de bug da organização é genérico.

- **Recomendação:** só o README até a v1.0.0, em inglês, com a interface em
  inglês e em português. Na v1.0.0, acrescentar as páginas no site de
  documentação, e considerar um formulário de relato de bug próprio, que peça o
  arquivo de diagnósticos, o modelo da TV e o firmware dela (uma substituição do
  formulário da organização, a ser declarada no `AGENTS.md`).

**Q16. A ordem depois do M1.** O plano segue com controle remoto e aplicativos
(M2), configurações de imagem e som (M3), configurações rápidas (M4). O modo de
som e o modo de jogo, que o IP Control não oferece nesta TV, só estão no M4.
**Recomendação: manter a ordem**, mas rodar o spike V13 cedo, durante o M2: ele
custa uma hora e diz se o M4 consegue mesmo entregar esses dois.

**Q17. Usar o token que o fork já tem, ou emparelhar de novo?** Quatro outros
projetos relatam TVs Samsung que guardam um único token de IP Control: um novo
emparelhamento desconecta o controlador anterior. Se a Q70C for uma delas,
emparelhar o nosso script de captura ou a nossa integração tira a TV do fork,
que é a única coisa que a liga hoje, até o fork ser emparelhado de novo.

- Opção A: reaproveitar o token do fork. O Rodrigo o copia uma vez do
  armazenamento do Home Assistant para um arquivo local (para o script de
  captura) e o digita na nossa configuração (para a integração). Nenhum pop-up,
  nada é desconectado, voltar para o fork é imediato. O custo é que um segredo é
  manuseado à mão, uma vez.
- Opção B: emparelhar de novo, com supervisão. Um pop-up para o script de
  captura e outro para a nossa integração, e depois de cada um o fork pode
  precisar do passo de emparelhamento dele de novo.
- Nos dois casos, o item V17 é executado primeiro, só lendo, para saber que tipo
  de TV é esta. Se ela guarda vários tokens, a pergunta desaparece e
  emparelhamos normalmente.
- **Recomendação: opção A** até o V17 ter uma resposta, com o campo opcional de
  token incluído no passo de configuração no M1
  ([seção 10.7](#107-emparelhamento-e-tokens)). É o único jeito de testar e de
  fazer a virada que pode ser desfeito a qualquer momento.

**Q18. Se a integração do próprio core aprender IP Control, nós continuamos?**
Uma pull request na biblioteca para isso está aberta, e o autor dela pretende
levá-la para a `samsungtv` do core ([risco R15](#19-riscos)). Não há data.

- O core passaria então a cobrir energia e entradas para esta TV. Não cobriria
  as configurações de imagem e de som, o canal de configurações rápidas, os
  nomes que a própria TV dá às entradas, nem os nomes e as traduções desejados
  aqui.
- **Recomendação:** continuar até o fim do M1 aconteça o que acontecer, porque a
  energia é necessária agora e as medições do M0 servem a qualquer um. Olhar de
  novo antes do M3: se o core já tiver energia e entradas até lá, ou nos
  limitamos ao que falta ao core, ou mantemos a nossa pelo desenho de cliente
  único e pelas configurações. Não é uma decisão para hoje; só queremos um
  sinal, caso o Rodrigo prefira esperar pelo core.

## 21. Referências

**A integração em uso e as origens dela**

- [TheFab21/ha-samsungtv-smart na 9.19.0](https://github.com/TheFab21/ha-samsungtv-smart/tree/9.19.0),
  e o
  [`IP_Control_Protocol_Reference.md`](https://github.com/TheFab21/ha-samsungtv-smart/blob/9.19.0/IP_Control_Protocol_Reference.md)
  dele
- [ollo69/ha-samsungtv-smart](https://github.com/ollo69/ha-samsungtv-smart)
- [Core do Home Assistant, `samsungtv` na 2026.12.3](https://github.com/home-assistant/core/tree/2026.12.3/homeassistant/components/samsungtv),
  a
  [documentação do usuário](https://www.home-assistant.io/integrations/samsungtv/)
  dela, e a
  [issue 166226 do core](https://github.com/home-assistant/core/issues/166226)
- [xchwarze/samsung-tv-ws-api](https://github.com/xchwarze/samsung-tv-ws-api) e
  a [pull request 236](https://github.com/xchwarze/samsung-tv-ws-api/pull/236)
  dele

**Outras integrações e bibliotecas** (seção 6; lidas em 2026-12-22)

- Com um cliente de IP Control:
  [anjulahettige/home-assistant-samsung-tv-ip-control](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control)
  ([arquitetura](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/ARCHITECTURE.md),
  [solução de problemas](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/TROUBLESHOOTING.md),
  [compatibilidade](https://github.com/anjulahettige/home-assistant-samsung-tv-ip-control/blob/main/docs/COMPATIBILITY.md)),
  [molhamalnasr/samsung-tizen-local](https://github.com/molhamalnasr/samsung-tizen-local)
  ([limitações](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/LIMITATIONS.md),
  [protocolo](https://github.com/molhamalnasr/samsung-tizen-local/blob/main/docs/PROTOCOL.md)),
  [ZainAjam/SamsungSmartTVLocal](https://github.com/ZainAjam/SamsungSmartTVLocal),
  [iloveicedgreentea/py-samsungtv](https://github.com/iloveicedgreentea/py-samsungtv),
  [NickWaterton/samsung-tv-ws-api](https://github.com/NickWaterton/samsung-tv-ws-api)
  ([estado de energia](https://github.com/NickWaterton/samsung-tv-ws-api/blob/master/docs/power-state.md))
- Outras abordagens locais:
  [mbillow/localthings](https://github.com/mbillow/localthings)
  ([página de TVs](https://github.com/mbillow/localthings/blob/main/docs/samsung-tv.md)),
  [Mrslimon/samstream](https://github.com/Mrslimon/samstream)
  ([configuração](https://github.com/Mrslimon/samstream/blob/main/docs/setup.md),
  [referência](https://github.com/Mrslimon/samstream/blob/main/docs/reference.md),
  [solução de problemas](https://github.com/Mrslimon/samstream/blob/main/docs/troubleshooting.md),
  [anúncio no fórum](https://community.home-assistant.io/t/i-made-a-samsung-tv-integration-that-knock-off-smartthing-and-control-it-fully-local-puts-your-cameras-and-alerts-on-the-screen-with-reverse-engineered-local-control/1036593))
- Sobre os canais do controle remoto e de arte:
  [andrewgbooth/ha-samsung-frame](https://github.com/andrewgbooth/ha-samsung-frame),
  [bonzanni/ha-samsung-tv-frame](https://github.com/bonzanni/ha-samsung-tv-frame)
  ([`AGENTS.md`](https://github.com/bonzanni/ha-samsung-tv-frame/blob/main/AGENTS.md)),
  [danalec/ha-samsungtv](https://github.com/danalec/ha-samsungtv)
- Mais antigos, parados ou fora do escopo:
  [jaruba/ha-samsungtv-tizen](https://github.com/jaruba/ha-samsungtv-tizen),
  [sermayoral/ha-samsungtv-encrypted](https://github.com/sermayoral/ha-samsungtv-encrypted),
  [kjanko/samsung-homeassistant-soundbar](https://github.com/kjanko/samsung-homeassistant-soundbar),
  [magnetgrouplabs/QuietThings](https://github.com/magnetgrouplabs/QuietThings),
  [JackJPowell/uc-intg-samsungtv](https://github.com/JackJPowell/uc-intg-samsungtv),
  o [binding do openHAB](https://www.openhab.org/addons/bindings/samsungtv)
- Integrações de hardware do core do Home Assistant:
  [`samsung_exlink`](https://www.home-assistant.io/integrations/samsung_exlink/),
  [`samsung_infrared`](https://www.home-assistant.io/integrations/samsung_infrared/);
  e o renderizador DLNA genérico dele,
  [`dlna_dmr`](https://www.home-assistant.io/integrations/dlna_dmr/)
- Fórum da comunidade:
  [SmartThings charging for API access](https://community.home-assistant.io/t/smartthings-charging-for-api-access-as-of-december-15th-2026/1032782)

**Documentos da Samsung e de protocolo**

- [Samsung, Consumer IP Control worksheet](https://image-us.samsung.com/SamsungUS/samsungbusiness/tv-ci-resources/Samsung-IP-Control.pdf)
- [Samsung, IP Command List 2023](https://image-us.samsung.com/SamsungUS/samsungbusiness/resources/pdfs/ip-command-list/IP-Command-List_2023.pdf)
- [Especificação JSON-RPC 2.0](https://www.jsonrpc.org/specification)
- [Especificação do protocolo DIAL](http://www.dial-multiscreen.org/dial-protocol-specification)
- [Especificações UPnP](https://openconnectivity.org/developer/specifications/upnp-resources/upnp/)
- [Wake-on-LAN](https://en.wikipedia.org/wiki/Wake-on-LAN), e a
  [`wake_on_lan`](https://www.home-assistant.io/integrations/wake_on_lan/) do
  Home Assistant

**Documentação do Home Assistant para desenvolvedores** (toda em
<https://contributors.home-assistant.io>)

- Integrações:
  [estrutura de arquivos](https://contributors.home-assistant.io/core/integrations/file-structure/),
  [entradas de configuração](https://contributors.home-assistant.io/core/integrations/config-entries/),
  [fluxo de configuração](https://contributors.home-assistant.io/core/integrations/config-flow/),
  [fluxo de opções](https://contributors.home-assistant.io/core/integrations/options-flow/),
  [reautenticação e reconfiguração](https://contributors.home-assistant.io/core/integrations/reauth-reconfigure/),
  [falhas na configuração](https://contributors.home-assistant.io/core/integrations/setup-failures/),
  [busca de dados](https://contributors.home-assistant.io/core/integrations/fetching-data/),
  [descoberta de rede](https://contributors.home-assistant.io/core/integrations/network-discovery/),
  [ações](https://contributors.home-assistant.io/core/integrations/actions/),
  [diagnósticos](https://contributors.home-assistant.io/core/integrations/diagnostics/),
  [reparos](https://contributors.home-assistant.io/core/integrations/repairs/),
  [categorias](https://contributors.home-assistant.io/core/integrations/categories/),
  [conectividade](https://contributors.home-assistant.io/core/integrations/connectivity/)
- Entidades:
  [nomes](https://contributors.home-assistant.io/core/entities/naming/),
  [reprodutor de mídia](https://contributors.home-assistant.io/core/entities/media-player/),
  [controle remoto](https://contributors.home-assistant.io/core/entities/remote/)
- Escala de qualidade:
  [visão geral](https://contributors.home-assistant.io/core/quality-scale/),
  [regras](https://contributors.home-assistant.io/core/quality-scale/rules/),
  [níveis](https://contributors.home-assistant.io/core/quality-scale/tiers/),
  [o arquivo da escala de qualidade](https://contributors.home-assistant.io/core/quality-scale/quality-scale-file/)
- [Testes](https://contributors.home-assistant.io/core/development/tests/)
- Marketplace:
  [como funciona](https://contributors.home-assistant.io/marketplace/how-it-works/),
  [guia de integrações](https://contributors.home-assistant.io/marketplace/guides/integrations/),
  [guia de testes](https://contributors.home-assistant.io/marketplace/guides/testing/),
  [guia do catálogo](https://contributors.home-assistant.io/marketplace/guides/catalog/),
  [estrutura do repositório](https://contributors.home-assistant.io/marketplace/reference/repository-structure/),
  [`hacs.json`](https://contributors.home-assistant.io/marketplace/reference/hacs-json/),
  [validação](https://contributors.home-assistant.io/marketplace/reference/validation/),
  e a
  [documentação do usuário](https://www.home-assistant.io/integrations/marketplace/)
- Blog de desenvolvedores, 2026:
  [listener de entrada de configuração e recargas](https://contributors.home-assistant.io/blog/2026/05/07/config-entry-listener-together-with-reloading-methods/),
  [motivos centrais de interrupção](https://contributors.home-assistant.io/blog/2026/09/28/central-config-flow-abort-reasons/),
  [Probatio](https://contributors.home-assistant.io/blog/2026/09/30/probatio-validation-engine/),
  [ganchos do ciclo de vida das entidades](https://contributors.home-assistant.io/blog/2026/10/12/new-entity-lifecycle-hooks/),
  [classe de informações do dispositivo](https://contributors.home-assistant.io/blog/2026/10/13/device-info-class/),
  [os resultados de fluxo exigem um step ID](https://contributors.home-assistant.io/blog/2026/10/23/flow-results-require-step-id/),
  [registro de problemas](https://contributors.home-assistant.io/blog/2026/10/28/issue-registry-refresh/),
  [`UpdateFailedUnreachable`](https://contributors.home-assistant.io/blog/2026/11/13/update-failed-unreachable/),
  [seções do README deixadas de fora do Marketplace](https://contributors.home-assistant.io/blog/2026/11/25/leave-readme-sections-out-of-the-marketplace/),
  [as novas integrações vão para o Marketplace](https://contributors.home-assistant.io/blog/2026/12/01/new-integrations-go-to-the-marketplace/),
  [conectividade no Marketplace](https://contributors.home-assistant.io/blog/2026/12/03/marketplace-connectivity/),
  [chaves de diagnósticos a mascarar](https://contributors.home-assistant.io/blog/2026/12/04/diagnostics-issues-to-redact/),
  [constantes de plataforma](https://contributors.home-assistant.io/blog/2026/12/18/platform-constants/)

**Ferramentas**

- [aiohttp, uso avançado do cliente](https://docs.aiohttp.org/en/stable/client_advanced.html)
  (impressões digitais de certificado)
- Core do Home Assistant,
  [`update_coordinator.py` na 2026.12.3](https://github.com/home-assistant/core/blob/2026.12.3/homeassistant/helpers/update_coordinator.py)
- [uv](https://docs.astral.sh/uv/)
- [`pytest-homeassistant` no PyPI](https://pypi.org/project/pytest-homeassistant/)
- [release-please, configuração por manifesto](https://github.com/googleapis/release-please/blob/main/docs/manifest-releaser.md)
- GitHub:
  [arquivos padrão de saúde da comunidade](https://docs.github.com/en/communities/setting-up-your-project-for-healthy-contributions/creating-a-default-community-health-file),
  [cobrança do Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions)

**Kanso Labs**

- [kanso-labs/home-assistant-smart-tv](https://github.com/kanso-labs/home-assistant-smart-tv),
  este repositório
- [kanso-labs/home-assistant-robot-vacuum-map](https://github.com/kanso-labs/home-assistant-robot-vacuum-map),
  o precedente, e o
  [`AGENTS.md`](https://github.com/kanso-labs/home-assistant-robot-vacuum-map/blob/main/AGENTS.md)
  dele
- [kanso-labs/.github](https://github.com/kanso-labs/.github#readme):
  [`CONVENTIONS.md`](https://github.com/kanso-labs/.github/blob/main/CONVENTIONS.md),
  [`PROJECTS.md`](https://github.com/kanso-labs/.github/blob/main/PROJECTS.md),
  [`labels.yaml`](https://github.com/kanso-labs/.github/blob/main/labels.yaml),
  [`renovate-config.json`](https://github.com/kanso-labs/.github/blob/main/renovate-config.json)
- [kanso-labs/actions](https://github.com/kanso-labs/actions#readme), e o
  [`_release-please.yaml`](https://github.com/kanso-labs/actions/blob/v4.9.1/.github/workflows/_release-please.yaml)
  dele, na v4.9.1
- [`config.js` do kanso-labs/renovate](https://github.com/kanso-labs/renovate/blob/main/config.js)
- docs.kansolabs.org:
  [commits e releases](https://docs.kansolabs.org/engineering/commits-and-releases),
  [Renovate](https://docs.kansolabs.org/engineering/renovate),
  [acompanhamento de projetos](https://docs.kansolabs.org/engineering/project-tracking)
