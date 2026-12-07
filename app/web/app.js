/* CorregIA — interface sem dependências externas. */
"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const ESTADO = { info: null, chatId: null, normasCarregadas: false, avCarregada: false, ingCarregada: false };

// ---------------------------------------------------------------- utilitários
let ABA = "";  // id desta aba (uma aba por vez: ver umaAbaPorVez)
async function api(url, opcoes = {}) {
  const o = { ...opcoes };
  o.headers = { ...(o.headers || {}) };
  if (o.pid) { o.headers["X-Pedido"] = o.pid; delete o.pid; }
  if (ABA) o.headers["X-Aba"] = ABA;
  if (o.json !== undefined) {
    o.method = o.method || "POST";
    o.headers["Content-Type"] = "application/json";
    o.body = JSON.stringify(o.json);
    delete o.json;
  }
  const r = await fetch(url, o);
  const tipo = r.headers.get("content-type") || "";
  const corpo = tipo.includes("json") ? await r.json() : await r.text();
  if (r.status === 409 && corpo && corpo.aba_desativada && window.abaDesativada) window.abaDesativada();
  if (!r.ok) throw new Error((corpo && corpo.detail) || corpo || r.statusText);
  return corpo;
}
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

/** Markdown mínimo e seguro (o texto é escapado antes): títulos, negrito, itálico, código, links, listas,
 *  citações e parágrafos. Basta para as respostas do assistente e os relatórios. */
function md(texto) {
  const linhas = esc(texto || "").split(/\r?\n/);
  const saida = [];
  let lista = null, para = [];
  const inline = (s) => s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, "$1<em>$2</em>")
    .replace(/(^|\s)_([^_]+)_(?=\s|$|[.,;:])/g, "$1<em>$2</em>")
    .replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  const fecharPara = () => { if (para.length) { saida.push(`<p>${inline(para.join(" "))}</p>`); para = []; } };
  const fecharLista = () => { if (lista) { saida.push(`</${lista}>`); lista = null; } };
  for (const l of linhas) {
    let m;
    if (!l.trim()) { fecharPara(); fecharLista(); continue; }
    if ((m = l.match(/^(#{1,4})\s+(.*)/))) { fecharPara(); fecharLista(); const n = Math.min(6, m[1].length + 1); saida.push(`<h${n}>${inline(m[2])}</h${n}>`); continue; }
    if (lista && /^\s{2,}\S/.test(l)) {  // continuação do item anterior (linha recuada)
      saida[saida.length - 1] = saida[saida.length - 1].replace(/<\/li>$/, " " + inline(l.trim()) + "</li>");
      continue;
    }
    if ((m = l.match(/^\s*[-*]\s+(.*)/))) { fecharPara(); if (lista !== "ul") { fecharLista(); saida.push("<ul>"); lista = "ul"; } saida.push(`<li>${inline(m[1])}</li>`); continue; }
    if ((m = l.match(/^\s*\d+[.)]\s+(.*)/))) { fecharPara(); if (lista !== "ol") { fecharLista(); saida.push("<ol>"); lista = "ol"; } saida.push(`<li>${inline(m[1])}</li>`); continue; }
    if ((m = l.match(/^&gt;\s?(.*)/))) { fecharPara(); fecharLista(); saida.push(`<blockquote>${inline(m[1])}</blockquote>`); continue; }
    fecharLista();
    para.push(l.replace(/\s{2}$/, "<br>"));
  }
  fecharPara(); fecharLista();
  return saida.join("\n");
}

function ocupado(botao, sim, texto) {
  if (!botao) return;
  if (sim) { botao.dataset.rotulo = botao.textContent; botao.textContent = texto || "Aguarde…"; botao.disabled = true; }
  else { botao.textContent = botao.dataset.rotulo || botao.textContent; botao.disabled = false; }
}

// ---------------------------------------------------------------- avisos (toasts)
function aviso(texto, tipo = "info", opcoes = {}) {
  const caixa = $("#avisos");
  const el = document.createElement("div");
  el.className = `aviso-flutuante ${tipo}`;
  el.setAttribute("role", tipo === "erro" || tipo === "alerta" ? "alert" : "status");
  el.innerHTML = `<span class="aviso-texto">${esc(texto)}</span>` +
    (opcoes.acao ? `<button type="button" class="pequeno">${esc(opcoes.acao)}</button>` : "") +
    `<button type="button" class="pequeno fantasma fechar" aria-label="Fechar aviso">✕</button>`;
  if (opcoes.acao) el.querySelector("button").onclick = () => { opcoes.aoClicar(); el.remove(); };
  el.querySelector(".fechar").onclick = () => el.remove();
  caixa.append(el);
  const ms = opcoes.ms ?? (tipo === "erro" ? 0 : tipo === "alerta" ? 12000 : 6000);
  if (ms) setTimeout(() => el.remove(), ms);
  return el;
}

// ---------------------------------------------------------------- um pedido por vez, com Cancelar
const PEDIDO = { atual: null, relogio: null };
const INICIA_PEDIDO = "#enviar, #form-rag button[type=submit], #form-dou button[type=submit], [data-ler], " +
  "#form-serv button, #form-sanc button, #form-emp button, [data-rem], #i-previa, #form-ing button[type=submit], #av-rodar";
function novoId() {
  return (window.crypto && crypto.randomUUID) ? crypto.randomUUID() : String(Date.now()) + Math.random().toString(16).slice(2);
}
function travarBotoes(travar) {
  $$(INICIA_PEDIDO).forEach((b) => {
    if (travar) { b.dataset.travado = "1"; b.disabled = true; b.title = "Aguarde ou cancele o pedido em andamento"; }
    else if (b.dataset.travado) { delete b.dataset.travado; b.disabled = false; b.removeAttribute("title"); }
  });
}
function mostrarBarra() {
  const p = PEDIDO.atual, barra = $("#pedido-barra");
  barra.hidden = false;
  const tique = () => { if (PEDIDO.atual) $("#pedido-texto").textContent = `${p.rotulo}… ${Math.round((Date.now() - p.t0) / 1000)} s`; };
  tique();
  PEDIDO.relogio = setInterval(tique, 1000);
}
function esconderBarra() { clearInterval(PEDIDO.relogio); $("#pedido-barra").hidden = true; }
/** Executa fn({signal, pid}) como O pedido em andamento. Outro pedido enquanto este roda: aviso, sem disparar. */
async function comPedido(rotulo, fn) {
  if (PEDIDO.atual) {
    aviso(`Já há um pedido em andamento (${PEDIDO.atual.rotulo}). Aguarde ou clique em Cancelar.`, "alerta");
    return { ignorado: true };
  }
  PEDIDO.atual = { id: novoId(), rotulo, ctrl: new AbortController(), t0: Date.now() };
  mostrarBarra(); travarBotoes(true);
  try {
    return await fn({ signal: PEDIDO.atual.ctrl.signal, pid: PEDIDO.atual.id });
  } catch (e) {
    if (e.name === "AbortError" || /pedido cancelado/.test(e.message)) return { cancelado: true };
    if (/Já há um pedido em andamento/.test(e.message)) { aviso(e.message, "alerta"); return { ignorado: true }; }
    throw e;
  } finally {
    PEDIDO.atual = null; esconderBarra(); travarBotoes(false);
  }
}
async function cancelarPedido() {
  const p = PEDIDO.atual;
  if (!p) return;
  try {
    const r = await api(`/api/pedido/${encodeURIComponent(p.id)}/cancelar`, { method: "POST" });
    aviso(r.aviso || "Pedido cancelado.", "info");
  } catch (e) { aviso("Pedido cancelado.", "info"); }
  p.ctrl.abort();
}

// ---------------------------------------------------------------- acessibilidade
const A11Y_PADRAO = { tamanho: 100, tema: "sistema", contraste: false, leitura: false, sublinhar: false, "sem-movimento": false };
function lerPrefs() { try { return { ...A11Y_PADRAO, ...JSON.parse(localStorage.getItem("corregia-a11y") || "{}") }; } catch (e) { return { ...A11Y_PADRAO }; } }
function aplicarPrefs(p) {
  const h = document.documentElement;
  p.tamanho = Math.max(80, Math.min(200, Number(p.tamanho) || 100));
  h.style.setProperty("--tamanho", p.tamanho + "%");
  if (p.tema === "sistema") delete h.dataset.tema; else h.dataset.tema = p.tema;
  for (const c of ["contraste", "leitura", "sublinhar", "sem-movimento"]) h.classList.toggle(c, !!p[c]);
  try { localStorage.setItem("corregia-a11y", JSON.stringify(p)); } catch (e) {}
  $("#a-tamanho").value = p.tamanho; $("#a-tamanho-v").textContent = p.tamanho + "%";
  $("#a-tema").value = p.tema;
  $("#a-c-contraste").checked = !!p.contraste; $("#a-c-leitura").checked = !!p.leitura;
  $("#a-c-sublinhar").checked = !!p.sublinhar; $("#a-c-movimento").checked = !!p["sem-movimento"];
  $("#a-contraste").setAttribute("aria-pressed", String(!!p.contraste));
  ajustarLeiaute();
}
function mudar(campo, valor) { const p = lerPrefs(); p[campo] = valor; aplicarPrefs(p); }
/** Leiaute pela largura em rem (cresce com a letra): com letra grande, uma coluna em vez de estourar a tela. */
function ajustarLeiaute() {
  const px = parseFloat(getComputedStyle(document.documentElement).fontSize) || 16;
  const rem = window.innerWidth / px;
  document.documentElement.classList.toggle("estreito", rem < 62);
  document.documentElement.classList.toggle("muito-estreito", rem < 36 || window.innerHeight / px < 30);
}
function iniciarA11y() {
  const d = $("#dlg-a11y");
  $("#a-abrir").onclick = () => d.showModal();
  $("#a-fechar").onclick = () => d.close();
  const passo = (delta) => mudar("tamanho", lerPrefs().tamanho + delta);
  $("#a-mais").onclick = $("#a-mais2").onclick = () => passo(10);
  $("#a-menos").onclick = $("#a-menos2").onclick = () => passo(-10);
  $("#a-tamanho").oninput = (e) => mudar("tamanho", Number(e.target.value));
  $("#a-tema").onchange = (e) => mudar("tema", e.target.value);
  $("#a-contraste").onclick = () => mudar("contraste", !lerPrefs().contraste);
  $("#a-c-contraste").onchange = (e) => mudar("contraste", e.target.checked);
  $("#a-c-leitura").onchange = (e) => mudar("leitura", e.target.checked);
  $("#a-c-sublinhar").onchange = (e) => mudar("sublinhar", e.target.checked);
  $("#a-c-movimento").onchange = (e) => mudar("sem-movimento", e.target.checked);
  $("#a-restaurar").onclick = () => aplicarPrefs({ ...A11Y_PADRAO });
  // Ctrl + / Ctrl - continuam funcionando (zoom do navegador); Alt+Shift+(+/-) muda só o texto
  document.addEventListener("keydown", (e) => {
    if (e.altKey && e.shiftKey && (e.key === "+" || e.key === "=")) { passo(10); e.preventDefault(); }
    if (e.altKey && e.shiftKey && (e.key === "-" || e.key === "_")) { passo(-10); e.preventDefault(); }
  });
  window.addEventListener("resize", ajustarLeiaute);
  aplicarPrefs(lerPrefs());
}

// ---------------------------------------------------------------- abas (WAI-ARIA: setas, Home/End)
function iniciarAbas(lista, aoMostrar) {
  const abas = $$('[role="tab"]', lista);
  const mostrar = (aba, focar) => {
    for (const a of abas) {
      const sel = a === aba;
      a.setAttribute("aria-selected", String(sel));
      a.tabIndex = sel ? 0 : -1;
      document.getElementById(a.getAttribute("aria-controls")).hidden = !sel;
    }
    if (focar) aba.focus();
    if (aoMostrar) aoMostrar(aba.id);
  };
  abas.forEach((a, i) => {
    a.addEventListener("click", () => mostrar(a));
    a.addEventListener("keydown", (e) => {
      const n = { ArrowRight: i + 1, ArrowLeft: i - 1, Home: 0, End: abas.length - 1 }[e.key];
      if (n !== undefined) { e.preventDefault(); mostrar(abas[(n + abas.length) % abas.length], true); }
    });
  });
}

// ---------------------------------------------------------------- estado / status
async function carregarEstado() {
  const st = $("#status");
  try {
    const e = await api("/api/estado");
    ESTADO.info = e;
    st.className = "status " + (e.online && !e.erro_indice ? "ok" : "erro");
    $("#status-texto").textContent = e.erro_indice ? "índice não construído"
      : (e.online ? `${e.trechos.toLocaleString("pt-BR")} trechos · modelos on-line` : "Ollama fora do ar (só busca)");
    $("#rag-modelo").innerHTML = e.modelos.map((m) => `<option ${m === e.modelo_padrao ? "selected" : ""}>${esc(m)}</option>`).join("");
    $("#modelo-atual").textContent = e.modelo_padrao + (e.modelo_carregando === e.modelo_padrao ? " (carregando…)" : "");
    $("#av-modelos").innerHTML = e.modelos.map((m) => `<label class="checagem"><input type="checkbox" value="${esc(m)}" ${m === e.modelo_padrao ? "checked" : ""}> ${esc(m)}</label>`).join("");
    $("#rag-k").value = e.k; $("#rag-temp").value = e.temperatura; $("#rag-max").value = e.max_tokens;
    for (const id of ["rag-k", "rag-temp", "rag-max"]) { const i = $("#" + id); $(`#${id}-v`).textContent = i.value; i.oninput = () => { $(`#${id}-v`).textContent = i.value; }; }
    $("#dou-desligado").hidden = e.dou; $("#form-dou").hidden = !e.dou;
    estadoTransparencia(e.transparencia, e.transparencia_chave);
    $("#lista-tipos").innerHTML = e.tipos.map((t) => `<option value="${esc(t)}">`).join("");
    $("#i-temas").innerHTML = e.temas.map((t) => `<label class="checagem"><input type="checkbox" value="${esc(t)}"> ${esc(t.replace(/_/g, " "))}</label>`).join("");
    if (e.erro_indice) mostrarMsgSistema(e.erro_indice);
  } catch (err) {
    st.className = "status erro"; $("#status-texto").textContent = "servidor indisponível";
  }
}

// ---------------------------------------------------------------- perguntar
const EXEMPLOS = [
  "Qual a diferença entre sindicância investigativa e sindicância acusatória?",
  "Qual o prazo para conclusão do PAD de rito ordinário?",
  "Quando se aplica o rito sumário do PAD?",
  "Quais penalidades a sindicância acusatória pode aplicar?",
  "O que é a investigação preliminar sumária (IPS)?",
  "Qual o prazo de prescrição da ação disciplinar para demissão?",
  "Busque no DOU penalidades de demissão aplicadas pelo INSS em 2025",
];
function mostrarMsgSistema(texto) {
  const v = $("#vazio"); if (v) v.insertAdjacentHTML("afterbegin", `<div class="aviso">${esc(texto)}</div>`);
}
function desenharMensagens(msgs) {
  const caixa = $("#mensagens");
  if (!msgs || !msgs.length) {
    caixa.innerHTML = "";
    caixa.append(VAZIO.cloneNode(true));
    ligarExemplos();
    return;
  }
  caixa.innerHTML = msgs.map((m) => `<div class="msg ${m.role === "user" ? "user" : "assistant"}">
    <span class="autor">${m.role === "user" ? "Você" : "CorregIA"}</span>${md(m.content)}</div>`).join("");
  caixa.scrollTop = caixa.scrollHeight;
}
let VAZIO;
function ligarExemplos() {
  const ex = $("#exemplos");
  if (!ex) return;
  ex.innerHTML = EXEMPLOS.slice(0, 6).map((e) => `<button type="button">${esc(e)}</button>`).join("");
  $$("button", ex).forEach((b) => (b.onclick = () => { $("#pergunta").value = b.textContent; $("#pergunta").focus(); }));
}
function desenharDetalhes(d) {
  if (!d) { $("#detalhes").textContent = ""; return; }
  const ln = [`<p class="det-item"><strong>Tempo:</strong> ${esc(d.segundos)} s · <strong>Modelo:</strong> <code>${esc(d.modelo)}</code></p>`];
  if (d.citadas.length) ln.push(`<p class="det-item"><strong>Fontes citadas:</strong> ${d.citadas.map(esc).join("; ")}</p>`);
  if (d.apoio.length) ln.push(`<p class="det-item"><strong>Material de apoio (não é norma):</strong> ${d.apoio.map(esc).join("; ")}</p>`);
  ln.push(`<p class="det-item"><strong>Ferramentas:</strong> ${d.ferramentas.length ? "" : "nenhuma (resposta direta)"}</p>`);
  if (d.ferramentas.length) ln.push("<ul>" + d.ferramentas.map((f) => {
    const args = Object.entries(f.args).map(([k, v]) => `${k}=${JSON.stringify(v)}`).join(", ");
    return `<li>${esc(f.nome)}${args ? ` <span class="ajuda">(${esc(args)})</span>` : ""}${f.ok ? "" : ` <span class="erro">⚠ ${esc(f.status)}</span>`}</li>`;
  }).join("") + "</ul>");
  if (d.trechos.length) {
    ln.push(`<details><summary>Trechos consultados (${d.trechos.length})</summary>` + d.trechos.map((t) =>
      `<div class="trecho"><strong>${esc(t.rotulo)}</strong>${t.vigente ? "" : ' <span class="revogado">— revogado/edição anterior</span>'}: ${esc(t.texto)}…</div>`).join("") + "</details>");
  }
  $("#detalhes").innerHTML = ln.join("");
}
const JUNTAR = { ativo: false, marcadas: new Set() };
async function carregarChats() {
  try {
    const lista = await api("/api/chats");
    $("#juntar-modo").hidden = lista.length < 2;
    $("#lista-chats").innerHTML = lista.length ? lista.map((c) => `<li class="${c.id === ESTADO.chatId ? "atual" : ""}">
      ${JUNTAR.ativo ? `<input type="checkbox" data-marcar="${esc(c.id)}" aria-label="Marcar para juntar: ${esc(c.titulo)}" ${JUNTAR.marcadas.has(c.id) ? "checked" : ""}>` : ""}
      <button type="button" class="titulo-chat" data-abrir="${esc(c.id)}" title="${esc(c.titulo)} · ${esc((c.atualizado || "").slice(0, 16).replace("T", " "))}"><span>${esc(c.titulo)}</span></button>
      <button type="button" class="pequeno perigo" data-excluir="${esc(c.id)}" aria-label="Excluir conversa ${esc(c.titulo)}">✕</button></li>`).join("")
      : '<li class="ajuda">Nenhuma conversa salva.</li>';
    $$("[data-marcar]").forEach((cx) => (cx.onchange = () => {
      cx.checked ? JUNTAR.marcadas.add(cx.dataset.marcar) : JUNTAR.marcadas.delete(cx.dataset.marcar);
      atualizarJuntar();
    }));
    $$("[data-abrir]").forEach((b) => (b.onclick = () => abrirChat(b.dataset.abrir)));
    $$("[data-excluir]").forEach((b) => (b.onclick = () => excluirChat(b.dataset.excluir, b)));
  } catch (e) { $("#lista-chats").innerHTML = `<li class="erro">${esc(e.message)}</li>`; }
}
async function abrirChat(id) {
  const d = await api("/api/chats/" + encodeURIComponent(id));
  ESTADO.chatId = id; desenharMensagens(d.mensagens);
  $("#detalhes").innerHTML = '<span class="ajuda">Conversa reaberta.</span>';
  carregarChats(); $("#pergunta").focus();
}
async function excluirChat(id, botao) {
  if (botao.dataset.confirmar !== "1") { botao.dataset.confirmar = "1"; botao.textContent = "Excluir?"; setTimeout(() => { botao.dataset.confirmar = ""; botao.textContent = "✕"; }, 4000); return; }
  await api("/api/chats/" + encodeURIComponent(id), { method: "DELETE" });
  if (ESTADO.chatId === id) { ESTADO.chatId = null; desenharMensagens([]); }
  carregarChats();
}
async function enviarPergunta(e) {
  e && e.preventDefault();
  const campo = $("#pergunta"), msg = campo.value.trim();
  if (!msg) return;
  if (PEDIDO.atual) { aviso(`Já há um pedido em andamento (${PEDIDO.atual.rotulo}). Aguarde ou clique em Cancelar.`, "alerta"); return; }
  const caixa = $("#mensagens");
  if ($("#vazio", caixa)) caixa.innerHTML = "";
  caixa.insertAdjacentHTML("beforeend", `<div class="msg user"><span class="autor">Você</span>${md(msg)}</div>
    <div class="msg assistant pensando" id="pensando"><span class="autor">CorregIA</span><span class="pontos" aria-hidden="true"><i></i><i></i><i></i></span>Consultando a legislação e os entendimentos… <span id="seg">0</span> s
      <button type="button" class="pequeno perigo cancelar-inline" id="cancelar-pensando">Cancelar</button></div>`);
  caixa.scrollTop = caixa.scrollHeight;
  $("#cancelar-pensando").onclick = cancelarPedido;
  if ($("#modelo-atual").textContent.includes("carregando")) {
    aviso("O modelo ainda está sendo carregado na memória: esta primeira resposta demora mais.", "info");
  }
  campo.value = "";
  const t0 = Date.now(), relogio = setInterval(() => { const s = $("#seg"); if (s) s.textContent = Math.round((Date.now() - t0) / 1000); }, 1000);
  ocupado($("#enviar"), true, "Respondendo…");
  try {
    const r = await comPedido("Respondendo à pergunta", (o) => api("/api/conversar", { json: { msg, chat_id: ESTADO.chatId }, ...o }));
    if (r.cancelado || r.ignorado) {
      const p = $("#pensando");
      if (p) { p.classList.remove("pensando"); p.innerHTML = '<span class="autor">CorregIA</span><span class="ajuda">Pedido cancelado. A pergunta voltou para o campo de texto.</span>'; }
      campo.value = msg;
      return;
    }
    ESTADO.chatId = r.chat_id;
    desenharMensagens(r.mensagens);
    desenharDetalhes(r.detalhes);
    carregarChats();
  } catch (err) {
    const p = $("#pensando"); if (p) { p.classList.remove("pensando"); p.innerHTML = `<span class="autor">CorregIA</span><span class="erro">Não consegui responder: ${esc(err.message)}</span>`; }
    campo.value = msg;
  } finally { clearInterval(relogio); ocupado($("#enviar"), false); campo.focus(); }
}
async function atualizarJuntar() {
  const n = JUNTAR.marcadas.size, rec = $("#juntar-recomendacao");
  $("#juntar-ok").textContent = `Juntar selecionadas (${n})`;
  $("#juntar-ok").disabled = n < 2;
  if (n < 2) { rec.hidden = true; return; }
  try {
    const r = await api("/api/chats/comparar", { json: { ids: [...JUNTAR.marcadas] } });
    const icone = { juntar: "✓", separar: "⚠", neutro: "•" }[r.recomendacao];
    rec.className = `recomendacao ${r.recomendacao}`;
    rec.innerHTML = `<strong>${icone} ${r.recomendacao === "juntar" ? "Recomendado juntar" : r.recomendacao === "separar" ? "Melhor manter separadas" : "Decisão sua"}</strong><br>${esc(r.motivo)}`;
    rec.hidden = false;
  } catch (e) { rec.hidden = true; }
}
async function sugerirJuncoes() {
  const caixa = $("#juntar-sugestoes");
  try {
    const grupos = await api("/api/chats/sugestoes");
    if (!grupos.length) { caixa.innerHTML = '<p class="ajuda">Nenhum grupo de conversas do mesmo assunto. Marque as que quiser juntar.</p>'; caixa.hidden = false; return; }
    caixa.innerHTML = '<p class="ajuda">Sugestões por assunto:</p>' + grupos.map((g, i) =>
      `<div class="sugestao-juncao"><span><strong>${esc(g.assunto)}</strong> · ${g.ids.length} conversas</span>
        <button type="button" class="pequeno" data-grupo="${i}" title="${esc(g.titulos.join(" | "))}">Marcar estas</button></div>`).join("");
    $$("[data-grupo]", caixa).forEach((b) => (b.onclick = () => {
      JUNTAR.marcadas = new Set(grupos[Number(b.dataset.grupo)].ids);
      carregarChats().then(atualizarJuntar);
    }));
    caixa.hidden = false;
  } catch (e) { caixa.hidden = true; }
}
function modoJuntar(ativo) {
  JUNTAR.ativo = ativo; JUNTAR.marcadas.clear();
  $("#juntar-recomendacao").hidden = true;
  if (ativo) sugerirJuncoes(); else $("#juntar-sugestoes").hidden = true;
  $("#juntar-modo").setAttribute("aria-pressed", String(ativo));
  $("#juntar-modo").textContent = ativo ? "Cancelar junção" : "⧉ Juntar conversas";
  $("#juntar-ok").hidden = !ativo; $("#juntar-ok").disabled = true; $("#juntar-ok").textContent = "Juntar selecionadas (0)";
  carregarChats();
}
async function exportarConversa() {
  if (!ESTADO.chatId) { aviso("Abra ou inicie uma conversa para exportar.", "info"); return; }
  try {
    const texto = await api(`/api/chats/${encodeURIComponent(ESTADO.chatId)}/exportar`);
    $("#exportar-texto").textContent = texto;
    $("#exportar-baixar").href = `/api/chats/${encodeURIComponent(ESTADO.chatId)}/exportar?baixar=true`;
    $("#dlg-exportar").showModal();
  } catch (e) { aviso(e.message, "erro"); }
}
function iniciarPerguntar() {
  $("#juntar-modo").onclick = () => modoJuntar(!JUNTAR.ativo);
  $("#juntar-ok").onclick = async () => {
    try {
      const r = await api("/api/chats/juntar", { json: { ids: [...JUNTAR.marcadas] } });
      aviso(`${JUNTAR.marcadas.size} conversas juntadas numa nova (as originais continuam salvas).`, "ok");
      modoJuntar(false); abrirChat(r.chat_id);
    } catch (e) { aviso(e.message, "erro"); }
  };
  $("#resumir").onclick = () => {
    if (!ESTADO.chatId) { aviso("Abra ou inicie uma conversa para resumir.", "info"); return; }
    $("#pergunta").value = "Resuma a conversa"; enviarPergunta();
  };
  $("#exportar").onclick = exportarConversa;
  $("#exportar-fechar").onclick = () => $("#dlg-exportar").close();
  $("#exportar-copiar").onclick = async () => {
    try { await navigator.clipboard.writeText($("#exportar-texto").textContent); aviso("Texto copiado.", "ok"); }
    catch (e) { aviso("Não foi possível copiar: selecione o texto e use Ctrl+C.", "alerta"); }
  };
  VAZIO = $("#vazio").cloneNode(true);
  ligarExemplos();
  $("#form-pergunta").addEventListener("submit", enviarPergunta);
  $("#pergunta").addEventListener("input", (e) => { const t = e.target; t.style.height = "auto"; t.style.height = Math.min(t.scrollHeight, window.innerHeight * 0.3) + "px"; });
  $("#pergunta").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) enviarPergunta(e); });
  $("#ver-lateral").onclick = () => {
    const l = $(".chat-layout"), aberta = l.classList.toggle("lateral-aberta");
    $("#ver-lateral").setAttribute("aria-expanded", String(aberta));
    $("#ver-lateral").textContent = aberta ? "Fechar detalhes" : "Detalhes e conversas";
  };
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && $(".chat-layout").classList.contains("lateral-aberta")) $("#ver-lateral").click(); });
  $("#nova").onclick = () => { ESTADO.chatId = null; desenharMensagens([]); $("#detalhes").innerHTML = '<span class="ajuda">Nova conversa.</span>'; carregarChats(); $("#pergunta").focus(); };
  $("#desfazer").onclick = async () => { if (!ESTADO.chatId) return; const r = await api(`/api/chats/${encodeURIComponent(ESTADO.chatId)}/desfazer`, { method: "POST" }); desenharMensagens(r.mensagens); };
  carregarChats();
}

// ---------------------------------------------------------------- DOU
const resultadoDou = (p, i) => `<div class="resultado">
    <div class="meta">DOU Seção ${esc(p.secao)} · ${esc(p.data)} · pág. ${esc(p.pagina)}${p.edicao ? ` · edição ${esc(p.edicao)}` : ""}</div>
    <div>${esc(p.trecho)}</div>
    <div class="acoes" style="margin-top:.35rem"><a href="${esc(p.link)}" target="_blank" rel="noopener">Abrir a página no DOU</a>
      <button type="button" class="pequeno" data-ler="${i}">Ler o texto aqui</button></div>
    <pre class="texto-pagina" hidden></pre></div>`;
function ligarLeituraDou(caixa, publicacoes) {
  $$("[data-ler]", caixa).forEach((b) => (b.onclick = () => lerPaginaDou(publicacoes[Number(b.dataset.ler)], b)));
}
async function buscarDou(e, pagina = 1) {
  e && e.preventDefault();
  const termos = $("#dou-termos").value.trim();
  if (!termos) return;
  const ano = $("#dou-ano").value, anoFim = $("#dou-ano-fim").value;
  if (ano && anoFim && ano !== anoFim) return buscarDouAnos(termos, ano, anoFim);
  const q = new URLSearchParams({ termos, secao: $("#dou-secao").value, inicio: $("#dou-inicio").value || "01/01", fim: $("#dou-fim").value || "31/12", pagina });
  if (ano || anoFim) q.set("ano", ano || anoFim);
  const caixa = $("#dou-resultados"), info = $("#dou-info"), botao = $('#form-dou button[type="submit"]');
  ocupado(botao, true, "Buscando…"); info.textContent = "";
  try {
    const r = await comPedido("Buscando no DOU", (o) => api("/api/dou?" + q, o));
    if (r.cancelado || r.ignorado) { info.textContent = r.cancelado ? "Busca cancelada." : ""; return; }
    const total = r.total, porPag = 10, paginas = Math.max(1, Math.ceil(total / porPag));
    info.textContent = `${total} publicação(ões) em ${r.ano}` + (r.aviso ? ` · ${r.aviso}` : "");
    caixa.hidden = false;
    caixa.innerHTML = (r.publicacoes.length ? r.publicacoes.map(resultadoDou).join("")
      : `<p>Nenhuma publicação. Tente outro ano, outra seção ou menos palavras. <a href="${esc(r.portal)}" target="_blank" rel="noopener">Buscar no portal in.gov.br</a></p>`)
      + (paginas > 1 ? `<div class="acoes" style="margin-top:.75rem"><button type="button" id="dou-ant" ${pagina <= 1 ? "disabled" : ""}>Anterior</button>
          <span class="ajuda">página ${pagina} de ${paginas}</span><button type="button" id="dou-prox" ${pagina >= paginas ? "disabled" : ""}>Próxima</button></div>` : "");
    ligarLeituraDou(caixa, r.publicacoes);
    if ($("#dou-ant")) $("#dou-ant").onclick = () => buscarDou(null, pagina - 1);
    if ($("#dou-prox")) $("#dou-prox").onclick = () => buscarDou(null, pagina + 1);
  } catch (err) { caixa.hidden = false; caixa.innerHTML = `<p class="erro">${esc(err.message)}</p>`; }
  finally { ocupado(botao, false); }
}
async function buscarDouAnos(termos, ano, anoFim) {
  const [ini, fim] = [Number(ano), Number(anoFim)].sort((a, b) => a - b);
  if (fim - ini + 1 > 10) { $("#dou-info").textContent = "No máximo 10 anos por busca."; return; }
  const q = new URLSearchParams({ termos, secao: $("#dou-secao").value, ano_ini: ini, ano_fim: fim,
    inicio: $("#dou-inicio").value || "01/01", fim: $("#dou-fim").value || "31/12" });
  const caixa = $("#dou-resultados"), info = $("#dou-info"), botao = $('#form-dou button[type="submit"]');
  ocupado(botao, true, "Buscando…"); info.textContent = `Uma consulta por ano (${fim - ini + 1}): pode levar um pouco.`;
  try {
    const r = await comPedido(`Buscando no DOU de ${ini} a ${fim}`, (o) => api("/api/dou/anos?" + q, o));
    if (r.cancelado || r.ignorado) { info.textContent = r.cancelado ? "Busca cancelada." : ""; return; }
    const avisos = [...new Set(r.anos.map((a) => a.aviso).filter(Boolean))];
    info.textContent = `${r.total} publicação(ões) de ${ini} a ${fim}` + (avisos.length ? ` · ${avisos.join(" · ")}` : "");
    const todas = [];
    caixa.hidden = false;
    caixa.innerHTML = r.anos.map((a) => {
      const itens = a.publicacoes.map((p) => resultadoDou(p, todas.push(p) - 1)).join("");
      const mais = a.total > a.publicacoes.length
        ? ` <button type="button" class="pequeno" data-ano-dou="${a.ano}">Ver todas de ${a.ano}</button>` : "";
      return `<h3>${a.ano} <span class="etiqueta">${a.total}</span>${mais}</h3>`
        + (itens || '<p class="ajuda">Nenhuma publicação neste ano.</p>');
    }).join("") + (r.total ? "" : `<p><a href="${esc(r.anos[0].portal)}" target="_blank" rel="noopener">Buscar no portal in.gov.br</a></p>`);
    ligarLeituraDou(caixa, todas);
    $$("[data-ano-dou]", caixa).forEach((b) => (b.onclick = () => {
      $("#dou-ano").value = b.dataset.anoDou; $("#dou-ano-fim").value = "";
      buscarDou(null, 1);
    }));
  } catch (err) { caixa.hidden = false; caixa.innerHTML = `<p class="erro">${esc(err.message)}</p>`; }
  finally { ocupado(botao, false); }
}
async function lerPaginaDou(p, botao) {
  const pre = botao.closest(".resultado").querySelector(".texto-pagina");
  if (!pre.hidden) { pre.hidden = true; return; }
  ocupado(botao, true, "Lendo…");
  try {
    const t = await comPedido("Lendo a página do DOU", (o) => api("/api/dou/pagina?" + new URLSearchParams({ data: p.data, pagina: p.pagina, jornal: p.jornal, foco: p.trecho }), o));
    if (t.cancelado || t.ignorado) { ocupado(botao, false); return; }
    pre.textContent = t;
  } catch (err) { pre.textContent = "Não foi possível ler a página (abra o link): " + err.message; }
  pre.hidden = false; ocupado(botao, false);
}
function iniciarDou() {
  $("#dou-ano").value = new Date().getFullYear();
  $("#form-dou").addEventListener("submit", buscarDou);
}

// ---------------------------------------------------------------- Portal da Transparência
function estadoTransparencia(definida, mascarada) {
  $("#t-sem-chave").hidden = !!definida; $("#t-conteudo").hidden = !definida;
  $("#cfg-estado").textContent = definida ? `Chave salva neste computador (${mascarada}).` : "Nenhuma chave salva.";
}
const soDigitos = (v) => (v || "").replace(/\D/g, "");
function mesPadrao() { const d = new Date(); d.setMonth(d.getMonth() - 3); return `${d.getFullYear()}${String(d.getMonth() + 1).padStart(2, "0")}`; }
async function consultaT(consulta, params, destino, botao) {
  const caixa = $(destino);
  caixa.innerHTML = '<p class="pensando">Consultando o Portal da Transparência…</p>';
  ocupado(botao, true, "Consultando…");
  try {
    const r = await comPedido("Consultando o Portal da Transparência", (o) => api("/api/transparencia/" + consulta, { json: { params }, ...o }));
    if (r.cancelado || r.ignorado) { caixa.innerHTML = r.cancelado ? '<p class="ajuda">Consulta cancelada.</p>' : ""; return r; }
    desenharT(r, caixa);
    return r;
  } catch (err) { caixa.innerHTML = `<p class="erro">${esc(err.message)}</p>`; }
  finally { ocupado(botao, false); }
}
function desenharT(r, caixa) {
  if (!r.itens.length) { caixa.innerHTML = `<div class="cartao"><p class="ajuda">Nenhum registro em ${esc(r.rotulo)}.</p></div>`; return; }
  caixa.innerHTML = `<h3>${esc(r.rotulo)} <span class="etiqueta">${r.itens.length}</span></h3>` + r.itens.map((it, i) => {
    const idServ = (it.campos.find(([k]) => k.startsWith("id (para")) || [])[1];
    const linhas = it.campos.filter(([k]) => !k.startsWith("id (para")).map(([k, v]) => `<div class="par"><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
    let bruto = it.bruto; try { bruto = JSON.stringify(JSON.parse(it.bruto), null, 2); } catch (e) {}
    const idRem = `rem-${Date.now()}-${i}`;
    return `<article class="cartao registro"><dl class="pares">${linhas}</dl>
      <div class="acoes">${idServ ? `<button type="button" class="pequeno" data-rem="${esc(idServ)}" data-alvo="${idRem}">Remuneração do mês</button>` : ""}</div>
      <div class="rem" id="${idRem}"></div>
      <details><summary>Dados completos (JSON da API)</summary><pre>${esc(bruto)}</pre></details></article>`;
  }).join("");
  $$("[data-rem]", caixa).forEach((b) => (b.onclick = () => {
    const mes = soDigitos($("#ts-mes").value) || mesPadrao();
    consultaT("remuneracao", { id: b.dataset.rem, mesAno: mes }, "#" + b.dataset.alvo, b);
  }));
}
function iniciarTransparencia() {
  $("#ts-mes").value = mesPadrao();
  let espera;
  $("#ts-orgao").addEventListener("input", (e) => {
    clearTimeout(espera);
    const q = e.target.value.trim();
    if (q.length < 2 || /^\d{5}\s/.test(q)) return;
    espera = setTimeout(async () => {
      try {
        const lista = await api("/api/transparencia/orgaos?" + new URLSearchParams({ q }));
        $("#lista-orgaos").innerHTML = lista.map((o) => `<option value="${esc(o.codigo)} — ${esc(o.descricao)}">`).join("");
      } catch (err) {}
    }, 300);
  });
  $("#t-ir-config").onclick = () => $("#aba-config").click();
  $("#form-serv").addEventListener("submit", (e) => {
    e.preventDefault();
    const p = { nome: $("#ts-nome").value.trim(), cpf: soDigitos($("#ts-cpf").value) };
    const orgao = $("#ts-orgao").value.trim();
    if (orgao) p[$("#ts-vinculo").value] = orgao;
    if (!p.cpf && !/^\d{3,6}/.test(orgao)) {
      $("#ts-res").innerHTML = '<p class="erro">A API do Portal exige o <strong>CPF</strong> ou o <strong>órgão</strong>. Digite o órgão (ex.: INSS) e escolha na lista.</p>';
      $("#ts-orgao").focus(); return;
    }
    consultaT("servidores", p, "#ts-res", e.submitter);
  });
  const porCpf = (consulta, campo, botao) => {
    const cpf = soDigitos($("#ts-cpf").value);
    if (cpf.length !== 11) { $("#ts-res").innerHTML = '<p class="erro">Esta consulta exige o CPF (11 dígitos).</p>'; return; }
    consultaT(consulta, { [campo]: cpf }, "#ts-res", botao);
  };
  $("#ts-viagens").onclick = (e) => porCpf("viagens", "cpf", e.target);
  $("#ts-cartao").onclick = (e) => porCpf("cartoes", "cpfPortador", e.target);
  $("#ts-pf").onclick = (e) => porCpf("pessoa_fisica", "cpf", e.target);
  $("#form-sanc").addEventListener("submit", (e) => {
    e.preventDefault();
    const cad = $("#tc-cad").value, doc = soDigitos($("#tc-doc").value), p = { nomeSancionado: $("#tc-nome").value.trim() };
    if (cad === "ceaf" && $("#tc-orgao").value.trim()) p.orgaoLotacao = $("#tc-orgao").value.trim();
    if (doc) p[cad === "ceaf" ? "cpfSancionado" : (cad === "cepim" || cad === "leniencia") ? "cnpjSancionado" : "codigoSancionado"] = doc;
    consultaT(cad, p, "#tc-res", e.submitter);
  });
  const cnpj = () => soDigitos($("#te-cnpj").value);
  $("#form-emp").addEventListener("submit", (e) => { e.preventDefault(); consultaT("pessoa_juridica", { cnpj: cnpj() }, "#te-res", e.submitter); });
  $("#te-contratos").onclick = (e) => consultaT("contratos", { cpfCnpj: cnpj() }, "#te-res", e.target);
  $("#te-sancoes").onclick = async (e) => {
    const c = $("#te-res"); c.innerHTML = "";
    for (const cad of ["cnep", "ceis"]) {
      const d = document.createElement("div"); d.id = "te-res-" + cad; c.append(d);
      await consultaT(cad, { codigoSancionado: cnpj() }, "#te-res-" + cad, e.target);
    }
  };
}
let carregandoAntes = "";
function avisosModelo(d) {
  (d.avisos || []).forEach((t) => aviso(t, /Pouca memória/.test(t) ? "alerta" : "info"));
  if (carregandoAntes && !d.carregando && d.carregados.includes(carregandoAntes)) aviso(`${carregandoAntes} carregado e pronto para uso.`, "ok");
  carregandoAntes = d.carregando || "";
  const outros = d.outros_carregados || [];
  $("#cfg-outros-modelos").innerHTML = outros.map((o) => `<div class="aviso">Também está na memória: <strong>${esc(o.nome)}</strong>
    (~${o.gb} GB), sem uso pelo app. <button type="button" class="pequeno" data-descarregar="${esc(o.nome)}">Descarregar</button></div>`).join("");
  $$("[data-descarregar]").forEach((b) => (b.onclick = () => descarregarModelo(b.dataset.descarregar)));
}
async function descarregarModelo(nome) {
  try { const d = await api("/api/config/descarregar", { json: { modelo: nome } }); avisosModelo(d); carregarModelos(); }
  catch (e) { aviso(e.message, "erro"); }
}
async function verificarModelosAoAbrir() {
  try {
    const d = await api("/api/config/modelos");
    if (d.carregando) { carregandoAntes = d.carregando; aviso(`Carregando o modelo ${d.carregando} em segundo plano; a primeira resposta pode demorar.`, "info"); setTimeout(carregarModelos, 4000); }
    (d.outros_carregados || []).forEach((o) => aviso(`${o.nome} (~${o.gb} GB) também está na memória e não é usado pelo app.`, "alerta",
      { acao: "Descarregar", aoClicar: () => descarregarModelo(o.nome), ms: 20000 }));
  } catch (e) {}
}
async function carregarModelos() {
  try {
    const d = await api("/api/config/modelos");
    avisosModelo({ ...d, avisos: [] });
    const gb = (m) => (m.gb ? `${m.gb} GB` : "");
    $("#cfg-modelos").innerHTML = d.modelos.map((m) => {
      const estado = d.carregando === m.nome ? '<span class="etiqueta">carregando…</span>'
        : d.carregados.includes(m.nome) ? '<span class="etiqueta ok">na memória</span>' : "";
      const fora = m.tools ? "" : ' <span class="ajuda">— sem suporte a ferramentas (não serve para o assistente)</span>';
      return `<label class="opcao-modelo${m.tools ? "" : " desabilitada"}"><input type="radio" name="modelo" value="${esc(m.nome)}"
        ${m.nome === d.atual ? "checked" : ""} ${m.tools ? "" : "disabled"}>
        <span><strong>${esc(m.nome)}</strong> <span class="ajuda">${esc(m.parametros || "")} · ${gb(m)}</span> ${estado}${fora}</span></label>`;
    }).join("");
    $("#modelo-atual").textContent = d.atual + (d.carregando === d.atual ? " (carregando…)" : "");
    $("#cfg-modelo-estado").textContent = `Em uso: ${d.atual}` + (d.carregando ? ` · carregando ${d.carregando}…` : "");
    if (d.carregando) setTimeout(carregarModelos, 4000);
  } catch (e) { $("#cfg-modelos").innerHTML = `<p class="erro">${esc(e.message)}</p>`; }
}
const TIPOS_EVENTO = { injecao_entrada: "pergunta bloqueada (injeção)", injecao_conteudo: "documento com frases de comando",
  vazamento_saida: "resposta bloqueada (vazamento)", host_recusado: "acesso recusado (host)",
  origem_recusada: "acesso recusado (outro site)", config_alterada: "configuração alterada" };
async function verEventos() {
  try {
    const ev = await api("/api/seguranca/eventos");
    $("#cfg-eventos-corpo").innerHTML = ev.length ? ev.map((e) => {
      const det = Object.entries(e).filter(([k]) => !["quando", "tipo"].includes(k))
        .map(([k, v]) => `${k}: ${Array.isArray(v) ? v.join(", ") : v}`).join(" · ");
      return `<tr><td>${esc((e.quando || "").replace("T", " "))}</td><td>${esc(TIPOS_EVENTO[e.tipo] || e.tipo)}</td><td class="ajuda">${esc(det)}</td></tr>`;
    }).join("") : '<tr><td colspan="3" class="ajuda">Nenhum evento registrado.</td></tr>';
    $("#cfg-eventos-tab").hidden = false;
  } catch (e) { aviso(e.message, "erro"); }
}
function iniciarConfig() {
  $("#cfg-eventos").onclick = verEventos;
  $("#ir-modelo").onclick = () => $("#aba-config").click();
  $("#aba-config").addEventListener("click", carregarModelos);
  $("#cfg-usar-modelo").onclick = async () => {
    const m = ($$('#cfg-modelos input[name="modelo"]:checked')[0] || {}).value;
    if (!m) return;
    aviso(`Trocando para ${m}…`, "info");
    try { const d = await api("/api/config/modelo", { json: { modelo: m } }); avisosModelo(d); carregarModelos(); }
    catch (err) { $("#cfg-modelo-estado").innerHTML = `<span class="erro">${esc(err.message)}</span>`; }
  };
  const msg = (t, erro) => { $("#cfg-estado").innerHTML = erro ? `<span class="erro">${esc(t)}</span>` : esc(t); };
  $("#form-chave").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await api("/api/config/transparencia", { json: { chave: $("#cfg-chave").value } });
      $("#cfg-chave").value = ""; estadoTransparencia(r.definida, r.mascarada);
      msg(`Chave salva neste computador (${r.mascarada}). Testando…`);
      msg(await api("/api/config/transparencia/testar", { method: "POST" }) + ` · salva (${r.mascarada}).`);
    } catch (err) { msg(err.message, true); }
  });
  $("#cfg-testar").onclick = async () => { msg("Testando…"); try { msg(await api("/api/config/transparencia/testar", { method: "POST" })); } catch (err) { msg(err.message, true); } };
  $("#cfg-remover").onclick = async () => {
    const b = $("#cfg-remover");
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "Confirmar remoção"; return; }
    b.dataset.confirmar = ""; b.textContent = "Remover";
    const r = await api("/api/config/transparencia", { json: { chave: "" } }); estadoTransparencia(r.definida, r.mascarada);
  };
}

// ---------------------------------------------------------------- procedimentos
const COMPARACOES = [
  "Qual a diferença entre IPS e sindicância investigativa?",
  "Qual a diferença entre sindicância acusatória e PAD?",
  "Qual a diferença entre o rito ordinário e o rito sumário do PAD?",
  "Qual a diferença entre PAD e PAR?",
  "Quando cabe o termo de ajustamento de conduta (TAC)?",
  "O que é a sindicância patrimonial e quando é instaurada?",
];
async function iniciarProcedimentos() {
  const perguntar = (texto) => { $("#aba-perguntar").click(); $("#pergunta").value = texto; $("#pergunta").focus(); };
  try {
    const ps = await api("/api/procedimentos");
    $("#proc-corpo").innerHTML = ps.map((p) => `<tr><th scope="row">${esc(p.nome)}</th><td>${p.siglas.map(esc).join(", ") || "—"}</td>
      <td>${esc(p.natureza)}</td><td>${esc(p.base) || "—"}</td><td class="ajuda">${p.outros_nomes.map(esc).join("; ")}</td>
      <td><button type="button" class="pequeno" data-p="${esc(p.nome)}">Perguntar</button></td></tr>`).join("");
    $$("[data-p]").forEach((b) => (b.onclick = () => perguntar(`O que é ${b.dataset.p}, qual a base legal, o prazo e quem conduz?`)));
  } catch (e) { $("#proc-corpo").innerHTML = `<tr><td colspan="6" class="erro">${esc(e.message)}</td></tr>`; }
  $("#comparacoes").innerHTML = COMPARACOES.map((c) => `<button type="button">${esc(c)}</button>`).join("");
  $$("#comparacoes button").forEach((b) => (b.onclick = () => perguntar(b.textContent)));
}

// ---------------------------------------------------------------- avançado: RAG
function iniciarRag() {
  $("#form-rag").addEventListener("submit", async (e) => {
    e.preventDefault();
    const botao = $('#form-rag button[type="submit"]');
    ocupado(botao, true, "Consultando…");
    $("#rag-resposta").innerHTML = ""; $("#rag-metricas").textContent = "";
    try {
      const r = await comPedido("Consulta (RAG)", (o) => api("/api/consultar", { ...o, json: {
        pergunta: $("#rag-pergunta").value, modelo: $("#rag-modelo").value, k: Number($("#rag-k").value),
        temperatura: Number($("#rag-temp").value), max_tokens: Number($("#rag-max").value), estilo: $("#rag-estilo").value,
        modo: $("#rag-modo").value, usar_limiar: $("#rag-limiar").checked, revogadas: $("#rag-revog").checked } }));
      if (r.cancelado || r.ignorado) { $("#rag-resposta").innerHTML = r.cancelado ? '<p class="ajuda">Consulta cancelada.</p>' : ""; return; }
      $("#rag-resposta").innerHTML = md(r.resposta) + (r.offline ? '<p class="aviso">Ollama fora do ar: só o trecho mais relevante.</p>' : "");
      const m = r.metricas;
      $("#rag-metricas").textContent = `modelo ${m.modelo} · total ${m.total_s} s (busca ${m.busca_s} s, LLM ${m.llm_s} s) · similaridade máx. ${m.sim_max} · limiar ${m.limiar} · JSON válido: ${m.json_valido} · tokens ${m.tokens}` + (m.abstencao ? ` · abstenção: ${m.abstencao}` : "");
      $("#rag-trechos").innerHTML = r.trechos.map((t) => `<div class="trecho"><strong>[${t.rank}] ${esc(t.rotulo)}</strong> · ${esc(t.hierarquia)} · ${esc(t.origem)}<br>${esc(t.texto)}</div>`).join("");
    } catch (err) { $("#rag-resposta").innerHTML = `<p class="erro">${esc(err.message)}</p>`; }
    finally { ocupado(botao, false); }
  });
}

// ---------------------------------------------------------------- avançado: ontologia
const SPARQL_EXEMPLO = `PREFIX prev: <http://previdia.local/ontologia#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos: <http://www.w3.org/2004/02/skos/core#>
SELECT ?artigo ?conceito WHERE {
  ?d prev:dispoeSobre ?c ; rdfs:label ?artigo . ?c skos:prefLabel ?conceito .
} LIMIT 25`;
async function filtrarOntologia() {
  const v = $("#onto-norma").value.split(" | ")[0].trim();
  $("#onto-grafo").srcdoc = "<p style='font-family:sans-serif'>Carregando o grafo…</p>";
  try { $("#onto-grafo").srcdoc = await api("/api/ontologia/grafo?" + new URLSearchParams({ norma: v })); } catch (e) { $("#onto-grafo").srcdoc = esc(e.message); }
  const rel = await api("/api/ontologia/relacoes?" + new URLSearchParams({ norma: v }));
  $("#onto-rel").innerHTML = rel.length ? rel.map((r) => `<tr><td>${esc(r.origem)}</td><td><strong>${esc(r.tipo)}</strong></td>
    <td>${esc(r.alcance || "—")}</td><td>${esc(r.norma)}</td>
    <td>${r.dispositivo === "norma inteira" ? '<strong class="revogado">norma inteira</strong>' : esc(r.dispositivo)}</td></tr>`).join("")
    : '<tr><td colspan="5" class="ajuda">Nenhuma relação.</td></tr>';
}
async function carregarOntologia() {
  if (ESTADO.normasCarregadas) return;
  ESTADO.normasCarregadas = true;
  try {
    const ns = await api("/api/normas");
    $("#lista-normas").innerHTML = ns.map((n) => `<option value="${esc(n.rotulo)} | ${esc(n.norma_id)}">`).join("");
    $("#i-normas").dataset.dados = JSON.stringify(ns);
    desenharNormasIndice();
  } catch (e) {}
  $("#sparql").value = SPARQL_EXEMPLO;
  filtrarOntologia();
}
function iniciarOntologia() {
  $("#onto-filtrar").onclick = filtrarOntologia;
  $("#onto-norma").addEventListener("keydown", (e) => { if (e.key === "Enter") filtrarOntologia(); });
  $("#form-hist").addEventListener("submit", async (e) => {
    e.preventDefault();
    const h = await api("/api/ontologia/historico?" + new URLSearchParams({ norma_id: $("#h-norma").value, artigo: $("#h-art").value }));
    $("#hist-saida").innerHTML = h.length ? "<ul>" + h.map((x) => `<li><strong>${esc(x.dispositivo || "dispositivo não identificado")}</strong>: ${esc(x.tipo)} por ${esc(x.norma)} — <em>${esc(x.evidencia)}</em> <span class="ajuda">(${esc(x.metodo)}, confiança ${x.confianca})</span></li>`).join("") + "</ul>"
      : '<p class="ajuda">Nenhuma alteração registrada (isso <strong>não</strong> garante vigência: confira o texto oficial).</p>';
  });
  $("#sparql-ir").onclick = async () => {
    try {
      const r = await api("/api/ontologia/sparql", { json: { consulta: $("#sparql").value } });
      $("#sparql-tab").innerHTML = `<thead><tr>${r.colunas.map((c) => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>` +
        r.linhas.map((l) => `<tr>${l.map((v) => `<td>${esc(v)}</td>`).join("")}</tr>`).join("") + "</tbody>";
    } catch (e) { $("#sparql-tab").innerHTML = `<tr><td class="erro">${esc(e.message)}</td></tr>`; }
  };
}

// ---------------------------------------------------------------- avançado: avaliação
async function carregarAvaliacao() {
  const r = await api("/api/avaliacao");
  const f = (v) => (typeof v === "number" ? v.toFixed(3) : esc(v ?? ""));
  $("#av-tab").innerHTML = r.recuperacao.length ? r.recuperacao.map((x) => `<tr><td>${esc(x.config)}</td><td class="num">${f(x["hit@1"])}</td><td class="num">${f(x["hit@5"])}</td><td class="num">${f(x["mrr@10"])}</td><td class="num">${f(x["ndcg@5"])}</td></tr>`).join("")
    : '<tr><td colspan="5" class="ajuda">Sem resultados ainda (rode a avaliação).</td></tr>';
  $("#av-galeria").innerHTML = r.imagens.map((n) => `<figure><img src="/resultados/img/${encodeURIComponent(n)}?t=${Date.now()}" alt="Gráfico ${esc(n)}" loading="lazy"><figcaption class="ajuda">${esc(n)}</figcaption></figure>`).join("");
}
function iniciarAvaliacao() {
  $("#av-atualizar").onclick = carregarAvaliacao;
  $("#av-rodar").onclick = async () => {
    const log = $("#av-log"), botao = $("#av-rodar");
    log.hidden = false; log.textContent = ""; ocupado(botao, true, "Rodando…");
    try {
      const r = await comPedido("Rodando a avaliação", async ({ signal, pid }) => {
        const resp = await fetch("/api/avaliacao", { method: "POST", signal, headers: { "Content-Type": "application/json", "X-Pedido": pid }, body: JSON.stringify({
          modelos: $$("#av-modelos input:checked").map((i) => i.value), so_recuperacao: $("#av-rec").checked,
          pensar: $("#av-pensar").checked, ampliado: $("#av-ampliado").checked }) });
        const leitor = resp.body.getReader(), dec = new TextDecoder();
        for (;;) { const { value, done } = await leitor.read(); if (done) break; log.textContent += dec.decode(value, { stream: true }); log.scrollTop = log.scrollHeight; }
        return {};
      });
      if (r.cancelado) log.textContent += "\n!! avaliação cancelada";
    } catch (e) { log.textContent += "\n" + e.message; }
    ocupado(botao, false); carregarAvaliacao();
  };
}

// ---------------------------------------------------------------- avançado: ingestão
function desenharNormasIndice() {
  const ns = JSON.parse($("#i-normas").dataset.dados || "[]"), f = $("#i-filtro").value.toLowerCase();
  const vis = ns.filter((n) => !f || (n.norma_id + " " + n.rotulo).toLowerCase().includes(f));
  $("#i-normas").innerHTML = vis.slice(0, 400).map((n) => `<tr><td><code>${esc(n.norma_id)}</code></td><td>${esc(n.rotulo)}</td><td class="num">${n.trechos}</td>
    <td><button type="button" class="pequeno perigo" data-rem="${esc(n.norma_id)}">Remover</button></td></tr>`).join("")
    + (vis.length > 400 ? `<tr><td colspan="4" class="ajuda">… mais ${vis.length - 400}; filtre para ver.</td></tr>` : "");
  $$("[data-rem]").forEach((b) => (b.onclick = async () => {
    if (b.dataset.confirmar !== "1") { b.dataset.confirmar = "1"; b.textContent = "Confirmar?"; return; }
    try { const r = await api("/api/ingestao/normas/" + encodeURIComponent(b.dataset.rem), { method: "DELETE" }); $("#i-res").innerHTML = md(r.relatorio); }
    catch (e) { $("#i-res").innerHTML = `<p class="erro">${esc(e.message)}</p>`; }
    recarregarNormas();
  }));
}
async function recarregarNormas() { const ns = await api("/api/normas"); $("#i-normas").dataset.dados = JSON.stringify(ns); desenharNormasIndice(); }
async function carregarIngestao() {
  if (ESTADO.ingCarregada) return;
  ESTADO.ingCarregada = true;
  const cad = await api("/api/ingestao/cadastradas");
  $("#lista-cad").innerHTML = cad.map((c) => `<option value="${esc(c)}">`).join("");
  if (!$("#i-normas").dataset.dados) recarregarNormas();
}
function origemIng() {
  const o = $("#i-origem").value;
  $$("[data-origem]").forEach((el) => (el.hidden = !el.dataset.origem.split(" ").includes(o)));
}
async function enviarIngestao(acao) {
  const fd = new FormData();
  fd.set("acao", acao);
  for (const el of $$("#form-ing [name]")) if (el.type !== "file") fd.set(el.name, el.value);
  fd.set("tema", $$("#i-temas input:checked").map((i) => i.value).join(","));
  const arq = $("#i-arq").files[0];
  if (arq && $("#i-origem").value === "arquivo") fd.set("arquivo", arq);
  $("#i-res").innerHTML = '<p class="pensando">Processando…</p>';
  try {
    const r = await comPedido(acao === "previa" ? "Pré-visualizando o documento" : "Ingerindo o documento", (o) => api("/api/ingestao", { method: "POST", body: fd, ...o }));
    if (r.cancelado || r.ignorado) { $("#i-res").innerHTML = r.cancelado ? '<p class="ajuda">Cancelado.</p>' : ""; return; }
    $("#i-res").innerHTML = md(r.relatorio) + (r.amostra.length ? `<details><summary>Primeiros trechos</summary><ul>${r.amostra.map((a) => `<li>${esc(a)}</li>`).join("")}</ul></details>` : "");
    if (acao !== "previa") recarregarNormas();
  } catch (e) { $("#i-res").innerHTML = `<p class="erro">Não foi possível: ${esc(e.message)}</p>`; }
}
function iniciarIngestao() {
  $("#i-origem").onchange = origemIng; origemIng();
  $("#i-filtro").oninput = desenharNormasIndice;
  $("#i-previa").onclick = () => enviarIngestao("previa");
  $("#form-ing").addEventListener("submit", (e) => { e.preventDefault(); enviarIngestao("ingerir"); });
  $("#i-recarregar").onclick = async () => { const r = await api("/api/ingestao/recarregar", { method: "POST" }); $("#i-res").innerHTML = md(r.relatorio); recarregarNormas(); };
  $("#i-cad").onchange = async () => {
    try {
      const d = await api("/api/ingestao/cadastradas/" + encodeURIComponent($("#i-cad").value));
      const mapa = { "i-nid": d.norma_id, "i-tipo": d.tipo, "i-num": d.numero, "i-ano": d.ano, "i-data": d.data, "i-titulo": d.titulo, "i-url": d.url, "i-dd": d.dou_data, "i-dp": d.dou_paginas, "i-da": d.dou_ancora };
      for (const [id, v] of Object.entries(mapa)) $("#" + id).value = v ?? "";
      $("#i-origem").value = d.origem; origemIng();
      $$("#i-temas input").forEach((i) => (i.checked = (d.tema || []).includes(i.value)));
    } catch (e) {}
  };
}

// ---------------------------------------------------------------- uma aba por vez
/* A trava fica no servidor (app/presenca.py): vale entre navegadores e janelas anônimas. A aba mantém uma conexão
   permanente (EventSource); se outra aba já está em uso, esta mostra o aviso e só inicia (sem chamar a API) quando a
   pessoa clica em "Usar nesta aba" — aí a outra fica desativada. A mesma conexão mostra ao servidor que o navegador
   está aberto: no Windows, fechada a janela, o CorregIA se encerra sozinho em 30 s.
   F5 não conta como outra aba: ao sair, a página guarda o id dela; ao voltar, manda esse id como "anterior". */
function umaAbaPorVez(iniciar) {
  if (!("EventSource" in window)) { iniciar(); return; }
  const anterior = sessionStorage.getItem("corregia-aba-saiu") || "";
  sessionStorage.removeItem("corregia-aba-saiu");
  ABA = (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random()}`).replace(/[^\w-]/g, "");
  const caixa = $("#aba-bloqueada"), titulo = $("#t-aba-bloqueada"), texto = $("#aba-bloqueada-texto"), botao = $("#aba-usar-aqui");
  let fonte = null, iniciado = false, desativada = false, perdida = null;
  const mostrar = (t, p, comBotao = true) => {
    titulo.textContent = t; texto.textContent = p; botao.hidden = !comBotao; botao.disabled = false;
    caixa.hidden = false; if (comBotao) botao.focus();
  };
  const conectar = (assumir) => {
    if (fonte) fonte.close();
    const q = new URLSearchParams({ aba: ABA });
    if (anterior && !iniciado) q.set("anterior", anterior);
    if (assumir) q.set("assumir", "true");
    fonte = new EventSource("/api/presenca?" + q);
    fonte.addEventListener("ok", () => {
      clearTimeout(perdida); perdida = null; desativada = false; caixa.hidden = true;
      if (!iniciado) { iniciado = true; iniciar(); }
    });
    fonte.addEventListener("ocupado", () => {
      fonte.close();
      mostrar("O CorregIA já está aberto em outra aba ou janela",
        "Para não sobrecarregar a máquina, ele funciona em uma aba por vez. Volte para a outra janela ou passe a usar esta (a outra fica desativada).");
    });
    fonte.addEventListener("desativada", () => {
      fonte.close(); desativada = true;
      mostrar("Esta aba foi desativada", "O CorregIA passou a ser usado em outra aba ou janela. Para voltar a usar esta, clique abaixo (a outra fica desativada).");
    });
    fonte.onerror = () => {  // o EventSource tenta reconectar sozinho; se não voltar, o servidor foi encerrado
      if (desativada || perdida) return;
      if (!iniciado && fonte.readyState === EventSource.CLOSED) {  // servidor sem /api/presenca (versão antiga): segue sem a trava
        fetch("/api/presenca/estado").then((r) => { if (r.status === 404 && !iniciado) { iniciado = true; caixa.hidden = true; iniciar(); } }).catch(() => {});
      }
      perdida = setTimeout(() => mostrar("O CorregIA foi encerrado",
        "A conexão com o programa caiu (ele se encerra sozinho quando a janela fica fechada). Abra de novo pelo atalho CorregIA na área de trabalho.", false), 8000);
    };
  };
  botao.onclick = () => { botao.disabled = true; conectar(true); };
  window.abaDesativada = () => { if (fonte) fonte.close(); desativada = true;
    mostrar("Esta aba foi desativada", "O CorregIA está em uso em outra aba ou janela. Para usar esta, clique abaixo (a outra fica desativada)."); };
  addEventListener("pagehide", () => {
    sessionStorage.setItem("corregia-aba-saiu", ABA);
    if (fonte) fonte.close();
    navigator.sendBeacon && navigator.sendBeacon("/api/presenca/sair?" + new URLSearchParams({ aba: ABA }));
  });
  addEventListener("pageshow", (e) => { if (e.persisted) location.reload(); });  // voltou do cache do navegador
  conectar(false);
}

// ---------------------------------------------------------------- início
document.addEventListener("DOMContentLoaded", () => umaAbaPorVez(() => {
  iniciarA11y();
  iniciarAbas($(".abas"), (id) => {
    if (id === "aba-sobre") api("/api/sobre").then((t) => ($("#sobre").innerHTML = md(t))).catch(() => {});
    if (id === "aba-avancado" && !ESTADO.avCarregada) { ESTADO.avCarregada = true; carregarAvaliacao().catch(() => {}); }
  });
  $$(".subabas").forEach((l) => iniciarAbas(l, (id) => {
    if (id === "sa-onto") carregarOntologia();
    if (id === "sa-ing") carregarIngestao().catch(() => {});
    if (id === "sa-aval") carregarAvaliacao().catch(() => {});
  }));
  iniciarTransparencia(); iniciarConfig();
  $("#pedido-cancelar").onclick = cancelarPedido;
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && PEDIDO.atual && !document.querySelector("dialog[open]")) cancelarPedido(); });
  verificarModelosAoAbrir();
  api("/api/pedido").then((p) => { if (p && !p.cancelado) aviso(`Há um pedido em andamento em outra aba ou janela: ${p.rotulo} (há ${p.segundos} s).`, "alerta"); }).catch(() => {});
  iniciarPerguntar(); iniciarDou(); iniciarProcedimentos(); iniciarRag(); iniciarOntologia(); iniciarAvaliacao(); iniciarIngestao();
  carregarEstado();
}));
