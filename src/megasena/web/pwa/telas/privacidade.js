// Privacidade e avisos: o que o app guarda, onde, e o que ele não é.
import { envio } from '../envio.js';
import { perguntarNome } from '../nome.js';
import { avisar, e } from '../util.js';

export const titulo = 'Privacidade e avisos';

export async function render(main) {
  main.onclick = async (ev) => {
    if (ev.target.closest('[data-acao="nome"]')) { await perguntarNome(); desenharBotao(); return; }
    const b = ev.target.closest('[data-acao="envio"]');
    if (!b) return;
    b.disabled = true;
    await envio.trocar();
    avisar(!envio.estado().desligado ? 'O administrador volta a ver os seus jogos.'
      : envio.apagado() ? 'Pronto: o administrador não vê mais os seus jogos.' : 'Sem internet agora. O administrador deixa de ver os seus jogos quando ela voltar.', 5000);
    desenharBotao();
  };
  main.innerHTML = `
    <section class="card"><h2 class="h2">Salvo no banco de dados</h2>
      <p class="sub" style="font-size:12px">O administrador do app vê os jogos que você salva e anota no Caderno, com valores e prêmios, e compara os acertos de todos. Vê também o
        nome que você digitou, se digitou. As anotações não aparecem para ele, e nenhum outro usuário vê os seus jogos. As dezenas mais escolhidas por todos, sem dizer por quem,
        ajudam nas sugestões em <a href="#/salvos">Salvos</a>.</p>
      <div id="botao-envio"></div></section>
    <section class="card"><h2 class="h2">Outros acessos</h2>
      <p class="sub">O site é hospedado na Cloudflare, que recebe os dados técnicos de qualquer acesso, como endereço IP e tipo de navegador,
        para entregar as páginas e proteger o serviço. O app não tem login, anúncios nem ferramenta de rastreio. Para barrar abusos,
        guarda o endereço IP por até 2 horas.</p>
      <p class="sub">Para trazer os resultados novos, o app consulta a Caixa e, se ela não responder, o projeto público
        <a href="https://github.com/guto-alves/loterias-api" rel="noopener" target="_blank">guto-alves/loterias-api</a>.
        Eles recebem o seu endereço IP e o número do concurso pedido, nunca os seus jogos.</p>
      <p class="sub">Se você ligar o aviso de resultado no <a href="#/caderno">Caderno</a>, o servidor guarda um endereço de aviso criado pelo seu
        navegador, e o aviso passa pelo serviço dele (Google, Apple, Mozilla ou Microsoft). Os seus jogos não vão junto: os acertos são
        conferidos no aparelho. Desligar o aviso apaga o endereço.</p>
      <p class="sub">O link de um bolão leva os jogos e as cotas no próprio endereço, depois do “#”. Essa parte não é enviada ao
        servidor, mas quem recebe o link vê os jogos. Nomes não entram.</p>
      <p class="sub">Se você usar o app por um assistente de IA (Claude, ChatGPT ou Gemini), as dezenas que você disser passam pelo assistente
        e pelo nosso servidor, que calcula a resposta e não guarda os jogos. O assistente não vê o seu Caderno nem os seus Salvos.</p></section>
    <section class="card"><h2 class="h2">Como apagar ou guardar</h2>
      <p class="sub">Primeiro toque no botão acima, que apaga os jogos que o administrador vê. Depois limpe os dados deste site no
        navegador ou desinstale o app. Cópias de segurança do servidor somem em até 30 dias. O app não devolve os jogos depois disso:
        exporte um backup em <a href="#/caderno">Caderno</a> ou <a href="#/salvos">Salvos</a> antes.</p></section>
    <section class="card"><h2 class="h2">O que este app não é</h2>
      <p class="sub">É um projeto independente, de estudo de estatística, sem vínculo com a Caixa. Não vende nem registra apostas.
        Só o resultado publicado pela Caixa tem valor oficial.</p>
      <p class="sub">Nenhuma análise prevê o próximo sorteio nem aumenta a chance de ganhar: 1 em 50.063.860 por aposta simples.</p></section>
    <section class="card"><h2 class="h2">18+ · Jogue com responsabilidade</h2>
      <p class="sub">Loteria é proibida para menores de 18 anos. Aposte só o que pode perder. Se o jogo estiver fazendo mal a você ou à sua família,
        procure apoio, por exemplo uma unidade de saúde do SUS.</p></section>
    <section class="card"><h2 class="h2">Contato</h2>
      <p class="sub">Dúvidas e problemas: <a href="https://github.com/415888/mega-anylises/issues" rel="noopener" target="_blank">página do projeto no GitHub</a>.</p></section>`;
  desenharBotao();
  window.addEventListener('ms:envio', desenharBotao);
}
export function sair() { window.removeEventListener('ms:envio', desenharBotao); }

async function desenharBotao() {
  const codigo = await envio.codigo();
  const el = document.getElementById('botao-envio');
  const nome = envio.nome();
  if (el) el.innerHTML = `${codigo ? `<p class="sub" style="font-size:12px">${nome ? `Seu nome: <b>${e(nome)}</b>` : 'Você não disse o seu nome.'}
      <button type="button" class="chip" data-acao="nome">${nome ? 'Mudar ou apagar' : 'Dizer o nome'}</button></p>
    <p class="sub" style="font-size:12px">Código deste aparelho, para o administrador reconhecer você: <b>${codigo}</b></p>` : ''}${envio.botao()}`;
}
