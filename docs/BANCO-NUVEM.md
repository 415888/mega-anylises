# Banco de jogos na Cloudflare e painel do administrador

Ninguém faz login. No app publicado, cada aparelho manda uma cópia do Caderno e dos Salvos para o banco
do app, e só o administrador vê esses jogos.

- **O nome é opcional.** Ao salvar o primeiro jogo, o app pergunta "Qual é o seu nome?" uma vez, e dá para
  pular. O navegador não informa o nome da conta Google ou Apple. Sem nome, o aparelho aparece no painel como
  "Aparelho 12", ou com o apelido que o administrador der. As anotações do Caderno, que são texto livre, não saem do aparelho.
- **Sem aviso nas telas de jogo.** A tela **Privacidade e avisos** diz que o administrador vê os jogos.
- **Dá para recusar.** Nessa tela, o botão "Não mostrar meus jogos ao administrador" para o envio e apaga o
  que o aparelho já mandou.
- **Não é backup da pessoa.** Sem login, o banco não devolve os jogos a outro aparelho. Para trocar de
  celular, use o backup em Salvos ou no Caderno.
- O app no PC (`python run.py web`) não envia nada.

## Abrir o painel

Uma vez, na Cloudflare: **Workers & Pages → mega-anylises-app → Settings → Variables and Secrets → Add**.
Tipo **Secret**, nome `CODIGO_ADMIN`, valor sorteado por um gerenciador de senhas, com 24 caracteres ou
mais. Nunca escreva o código no repositório, que é público.

1. No navegador do seu celular, abra o endereço do app com `#/admin` no fim. No PC, use a aba **Administrador**
   do site. Toque em **Ligar ou trocar o autenticador**, digite o `CODIGO_ADMIN` e leia o
   QR code com o Google Authenticator ou o Microsoft Authenticator (ou digite a chave). O QR code é
   desenhado no próprio navegador (`web/pwa/qr.js`), porque contém a chave.
2. Abra o painel com o `CODIGO_ADMIN` e o código de 6 dígitos.

O painel mostra as dezenas mais escolhidas, os jogos iguais entre aparelhos e os jogos de cada um, só para
leitura.

**O botão não aparece para os usuários.** Depois da primeira entrada, **Mais → Administrador** passa a aparecer
só naquele aparelho. Limpar os dados do navegador tira o botão. No iPhone, o app instalado e o Safari guardam
os dados separados: use o painel no Safari. Esconder o botão não é a proteção: quem digitar o endereço vê a tela
de entrada, e o servidor não entrega nada sem os dois códigos.

Perdeu o
celular do autenticador? Ligue de novo com o `CODIGO_ADMIN`. Ligue também a verificação em duas etapas na
Cloudflare e no GitHub: quem entra neles controla o app.

## Pelo site no computador

O mesmo painel abre na aba **Administrador** do site no PC (`python run.py web` ou Docker), em
`http://127.0.0.1:8000`. Os códigos são os mesmos, e o que você faz ali vale no app: os dados continuam na
Cloudflare.

- O servidor do PC só repassa os pedidos do painel (`web/admin_site.py`). Ele não guarda nem registra o
  `CODIGO_ADMIN`, o código do autenticador ou a sessão, que fica num cookie do navegador fora do alcance das telas.
- Só abre no próprio computador, por `127.0.0.1` ou `localhost`. Pela rede de casa, por um túnel ou num
  servidor público a aba some e o servidor recusa: ali o código poderia ser visto.
- As combinações por score vão para a aba **Salvos** do site. Só no modo servidor (`docker-compose.yml`,
  com `MEGASENA_PUBLICO=1`) o site não guarda jogos.
- O resultado da competição vem do banco do site. Se faltar o concurso, use **Buscar o resultado agora**.
- Para testar com `npx wrangler dev`, defina `MEGASENA_APP_URL=http://127.0.0.1:8787`.

## Aceitar os aparelhos

Só você decide quem entra. Todo aparelho novo aparece no painel em **Aparelhos esperando você**, com um código
curto e a quantidade de jogos. Os que já estavam no banco antes desta versão também esperam.

- **Saber de quem é.** O painel mostra o nome que a pessoa digitou. Ninguém confere esse nome: na dúvida, ou se
  ela pulou, compare o código, que ela vê em **Mais → Privacidade e avisos**. Ali ela também muda ou apaga o nome.
- **Aceitar.** Os jogos entram no painel, na competição e nos totais das sugestões. Vale a hora em que
  chegaram, não a da aceitação.
- **Recusar.** Apaga do banco os jogos e o nome do aparelho e não guarda os próximos. No aparelho da pessoa nada muda.
- **Mudar de ideia.** Dá para recusar um aparelho aceito, em **Ver jogos**, e aceitar um recusado: os jogos
  voltam quando a pessoa abrir o app, com a hora nova.
- Quem para o envio e religa, ou limpa os dados do navegador, volta como aparelho novo.

## Sugestões que aprendem

Em **Salvos → Sugestão no seu gosto**, o app sorteia jogos com mais peso para as dezenas que a própria
pessoa costuma escolher (conta feita no aparelho) e prefere as dezenas que menos gente escolhe. A chance
de ganhar é a mesma de qualquer jogo. O que muda é a tendência de dividir o prêmio com menos gente.

A popularidade sai uma vez por dia, em três faixas (pouco, médio e muito escolhida), com ruído estatístico
e só com 20 aparelhos aceitos ou mais. Um usuário não consegue deduzir dela o jogo de outro. Jogos sugeridos pelo
app não entram no aprendizado.

## Combinações por score

No painel, **Escolher combinações por score** lista jogos aprovados pelas regras com o score da análise (o
mesmo de Jogar e de Buscar) acima de um mínimo, 9 no início. Os marcados vão para a coleção **Score** dos Salvos do administrador e
não entram no aprendizado das sugestões. O score organiza a escolha; não aumenta a chance de ganhar, e a
tela mostra a comparação com os sorteios reais até 2024 (as tabelas do score usam dados de 2025 em diante).

O botão só aparece com o painel aberto, mas a conta (`/api/score`) usa apenas sorteios públicos e o código
do repositório: não é segredo.

## Competição: quem acertou mais

No painel, **Competição: quem acertou mais** ordena os aparelhos pelo maior número de acertos num concurso.
O ranking se refaz quando o resultado entra no app. Em **Ver jogos**, dê um apelido a cada aparelho para
saber quem é quem.

- **Quais jogos valem.** Os do Caderno, no concurso anotado, e os Salvos, em qualquer concurso. Dá para
  contar só o Caderno. O mesmo jogo no mesmo aparelho conta uma vez.
- **Prazo.** Só entra jogo que chegou ao banco antes do fim das apostas: 22h da véspera nos sorteios das 11h
  (domingo e 1º de janeiro) e 20h do dia nos outros. A tela deixa corrigir. A hora é a do servidor; mudar as
  dezenas ou o concurso conta como jogo novo. Quem jogou sem internet e só enviou depois fica de fora.
- **Jogos de antes desta versão** valem pela hora do último envio do aparelho.
- **Empate.** Mesmo acerto, mesma posição. Como quem tem mais jogos tende a acertar mais, a tela mostra a
  chance de jogos ao acaso chegarem ao mesmo acerto. É sorte, não previsão.

## Reset

No painel, **Reset** zera os jogos de todos: as mais escolhidas, os repetidos, a
competição e os totais recomeçam vazios. Faça depois de conferir a Mega da Virada.

- **Cópia antes.** O botão só libera depois de baixar a planilha (`.csv`) com os jogos dos aparelhos aceitos.
  Depois é preciso digitar `Reset`. O reset não tem volta, e a planilha não é importada de novo no painel.
- **O que continua.** Os aparelhos aceitos, os recusados, os nomes, os apelidos e o autenticador.
- **Quem está esperando** também tem os jogos zerados, e eles não vão na planilha: aceite antes, se quiser guardá-los.
- **No celular de cada pessoa nada é apagado.** O app reenvia tudo o que tem, e o banco reconhece e ignora os
  jogos de antes do reset. Conta de novo o jogo salvo ou anotado depois, e a anotação antiga do Caderno em que a
  pessoa mudar o concurso ou as dezenas. Para repetir um jogo dos Salvos, é preciso apagar e salvar de novo.
- **Exceções.** Quem estava sem internet manda depois os jogos que o banco ainda não conhecia. Quem para o envio e
  religa volta como aparelho novo, com todos os jogos, e espera você aceitar.
- Os sorteios da Caixa não mudam.

## Aviso de resultado

De 10 em 10 minutos (`triggers` no `wrangler.jsonc`), o Worker consulta a Caixa e a reserva. Se saiu sorteio, ele acorda
os aparelhos que ligaram o aviso no Caderno (`contas/avisos.js`, padrão Web Push).

- **Nada para configurar.** O par de chaves que assina os avisos nasce no primeiro uso e fica só no banco.
- **O aviso vai vazio.** O aparelho busca o resultado em `/contas/resultado` e cruza com a cópia dos jogos que está nele.
  O banco guarda só o endereço de aviso criado pelo navegador, sem ligação com o registro de jogos.
- **Limites.** Cada execução avisa até 40 aparelhos, e os outros recebem na seguinte. Sorteio com mais de 3 dias não
  vira aviso. Um endereço cancelado, ou que falha 5 vezes, sai do banco.
- **Testar no PC.** `npx wrangler dev --test-scheduled` e depois abrir `/__scheduled?cron=*`.

## Proteção

- O painel fecha em 30 minutos. O código do autenticador só vale uma vez.
- O segredo do autenticador fica cifrado (AES-256-GCM) com uma chave tirada do `CODIGO_ADMIN`, que não
  está no banco. Se o `CODIGO_ADMIN` mudar, ligue o autenticador de novo.
- Dez erros do mesmo IP bloqueiam por 15 minutos. O IP some do banco em até 2 horas.
- O código de cada aparelho fica no banco só como resumo (SHA-256).
- A segurança não depende de esconder o código: quem lê o repositório continua sem o `CODIGO_ADMIN` e sem
  o autenticador. As telas de qualquer site chegam ao navegador e sempre podem ser lidas.

## Como funciona

| Arquivo | Papel |
|---|---|
| `src/megasena/web/contas/nucleo.js` | rotas `/contas/*`: receber e apagar jogos, totais e painel |
| `src/megasena/web/contas/totp.js` | código do autenticador e a cifra do segredo |
| `src/megasena/web/contas/banco.js` | o banco: um Durable Object com SQLite, criado pelo deploy |
| `src/megasena/web/pwa/envio.js` | envio e pedidos do painel |
| `src/megasena/web/pwa/dados-envio.js` | o que é enviado, validado nos dois lados |
| `src/megasena/web/pwa/competicao.js` | prazo, jogos que valem e ranking da competição |
| `src/megasena/web/pwa/gosto.js` | sugestões a partir do gosto da pessoa e dos totais |
| `src/megasena/web/pwa/telas/admin.js`, `telas/admin-score.js`, `telas/admin-competicao.js`, `telas/admin-resetar.js` | as telas do painel |
| `src/megasena/web/admin_site.py`, `web/static/admin.*` | a aba Administrador do site no PC |

- O aparelho grava primeiro nele mesmo e envia depois; sem internet, o envio espera.
- O nome `Contas` (classe e endereço) vem da primeira versão, que tinha login. Trocar a classe exigiria
  migrar o banco. As tabelas `conta` e `sessao` daquela versão continuam no banco, sem uso.
- Prévias de PR usam um banco separado.

Testar no PC: `python run.py pwa construir`, crie `.dev.vars` com `CODIGO_ADMIN=...` (já no
`.gitignore`) e rode `npx wrangler dev`.
