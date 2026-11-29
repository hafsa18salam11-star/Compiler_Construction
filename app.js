let currentData = null;
let currentStepIdx = -1;
let playTimer = null;
let voiceEnabled = false;
let currentLang = "en"; // "en", "roman", "ur"

let oppData = null;
let oppStepIdx = -1;
let oppPlayTimer = null;

const PRESETS = {
  expr: {
    grammar: "E -> T E'\nE' -> + T E' | ε\nT -> F T'\nT' -> * F T' | ε\nF -> ( E ) | id",
    input: "id + id * id"
  },
  ifelse: {
    grammar: "S -> i E t S S' | a\nS' -> e S | ε\nE -> b",
    input: "i b t a e a"
  },
  parens: {
    grammar: "S -> ( S ) S | ε",
    input: "( ( ) ) ( )"
  },
  leftrec: {
    grammar: "E -> E + T | T\nT -> id",
    input: "id + id"
  }
};

const GUIDE_TEXTS = {
  en: {
    g1: "FIRST(X) is the set of terminal symbols that can appear at the start of any string derived from X (plus ε if X can derive empty string). FOLLOW(A) is the set of terminals that can appear immediately after non-terminal A in a valid sentential form, with '$' added to FOLLOW of the start symbol.",
    g2: "LL(1) is a top-down predictive parser scanning Left-to-right, producing a Leftmost derivation with 1 lookahead token. It uses parsing table M[Top, Lookahead], pops a non-terminal, and pushes the chosen rule's right-hand side in reverse order.",
    g3: "Operator Precedence Parsing (OPP) is a bottom-up shift-reduce parser for expressions. It compares stack top terminal and input lookahead using <· (shift), =· (shift), and ·> (reduce handle)."
  },
  roman: {
    g1: "FIRST(X) ka matlab wo terminals hain jo X se banne wali kisi bhi string ke shuru mein aa sakte hain (aur agar X khali ho sakta hai to ε bhi). FOLLOW(A) ka matlab wo terminals hain jo non-terminal A ke foran baad aa sakte hain, aur start symbol ke FOLLOW mein '$' hamesha hota hai.",
    g2: "LL(1) aik top-down parser hai jo Left-to-right scan karta hai, Leftmost derivation banata hai, aur 1 lookahead token dekhta hai. Ye table M[Top, Lookahead] se rule nikaal kar symbols ko ulte order mein stack mein push karta hai.",
    g3: "Operator Precedence Parsing (OPP) aik bottom-up shift-reduce parser hai. Ye stack aur input ke darmiyan <·, =· (shift) aur ·> (reduce handle) ka relation dekh kar kaam karta hai."
  },
  ur: {
    g1: "FIRST(X) ان ٹرمینلز کا مجموعہ ہے جو X سے بننے والی کسی بھی اسٹرنگ کے شروع میں آ سکتے ہیں (اور اگر X خالی ہو سکتا ہے تو ε بھی شامل ہوتا ہے)۔ FOLLOW(A) ان ٹرمینلز کا سیٹ ہے جو نان ٹرمینل A کے فوراً بعد آ سکتے ہیں، جبکہ اسٹارٹ سمبل کے FOLLOW میں '$' شامل ہوتا ہے۔",
    g2: "LL(1) ایک ٹاپ ڈاؤن پارسر ہے جو بائیں سے دائیں پڑھتا ہے، لیفٹ موسٹ ڈیریویشن بناتا ہے، اور ایک لک اہیڈ ٹوکن استعمال کرتا ہے۔ یہ ٹیبل M[Top, Lookahead] سے رول لے کر سمبلز کو الٹی ترتیب میں اسٹیک میں پش کرتا ہے۔",
    g3: "آپریٹر پریسیڈنس پارسنگ (OPP) ایک باٹم اپ شفٹ ریڈیوس پارسر ہے۔ یہ <· اور =· پر شفٹ (Shift) اور ·> پر ہینڈل ریڈیوس (Reduce) کرتا ہے۔"
  }
};

function getStepExplanation(step) {
  if (!step) return "";
  if (currentLang === "ur") return step.explanation_ur || step.explanation_en;
  if (currentLang === "roman") return step.explanation_roman || step.explanation_en;
  return step.explanation_en;
}

function renderGuideTexts() {
  const pack = GUIDE_TEXTS[currentLang] || GUIDE_TEXTS.en;
  document.getElementById("guide1Text").innerText = pack.g1;
  document.getElementById("guide2Text").innerText = pack.g2;
  document.getElementById("guide3Text").innerText = pack.g3;
}

function onLanguageChange() {
  currentLang = document.getElementById("langSelect").value;
  renderGuideTexts();
  if (currentData && currentStepIdx >= 0) {
    const step = currentData.simulation.steps[currentStepIdx];
    document.getElementById("liveBanner").innerHTML = `<strong>Step ${step.step} [${step.action_type}]:</strong> ${getStepExplanation(step)}`;
  }
  if (oppData && oppStepIdx >= 0) {
    const st = oppData.steps[oppStepIdx];
    document.getElementById("oppBanner").innerHTML = `<strong>Step ${st.step} [${st.action}]:</strong> ${getStepExplanation(st)}`;
  }
  if (voiceEnabled) {
    speakCurrentStep(document.querySelector(".tab.active").dataset.tab === "opp" ? "opp" : "ll1", true);
  }
}

function switchTab(tabName) {
  document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach(p => p.classList.toggle("active", p.id === `tab-${tabName}`));
}

function toggleVoice() {
  voiceEnabled = !voiceEnabled;
  const btn = document.getElementById("voiceToggleBtn");
  btn.textContent = voiceEnabled ? "🔊 Voice Narrator: ON" : "🔊 Voice Narrator: OFF";
  btn.classList.toggle("active", voiceEnabled);
  if (voiceEnabled) {
    const msg = currentLang === "ur"
      ? "وائس نریٹر آن کر دیا گیا ہے۔ اب ہر اسٹیپ کی آواز سنائی جائے گی۔"
      : currentLang === "roman"
      ? "Voice narrator on kar diya gaya hai. Ab har step ki aawaz aayegi."
      : "Voice narrator enabled. Parsing steps will be narrated automatically.";
    speakText(msg, true);
  } else if ("speechSynthesis" in window) {
    window.speechSynthesis.cancel();
  }
}

function speakText(text, force = false) {
  if ((!voiceEnabled && !force) || !("speechSynthesis" in window) || !text) return;
  window.speechSynthesis.cancel();
  const clean = text.replace(/ε/g, "epsilon").replace(/->/g, " derives ");
  const utter = new SpeechSynthesisUtterance(clean);

  if (currentLang === "ur") {
    const voices = window.speechSynthesis.getVoices();
    const urVoice = voices.find(v => v.lang && v.lang.toLowerCase().startsWith("ur"));
    if (urVoice) {
      utter.voice = urVoice;
      utter.lang = urVoice.lang;
    } else {
      utter.lang = "ur-PK";
    }
  } else {
    utter.lang = "en-US";
  }

  utter.rate = 1.0;
  window.speechSynthesis.speak(utter);
}

function speakCurrentStep(mode, force = false) {
  if (mode === "opp" && oppData && oppStepIdx >= 0) {
    speakText(getStepExplanation(oppData.steps[oppStepIdx]), force);
  } else if (currentData && currentStepIdx >= 0) {
    speakText(getStepExplanation(currentData.simulation.steps[currentStepIdx]), force);
  }
}

function loadPreset(key) {
  document.getElementById("grammarInput").value = PRESETS[key].grammar;
  document.getElementById("tokenInput").value = PRESETS[key].input;
  analyzeGrammar();
}

async function analyzeGrammar() {
  stopPlay();
  const grammar = document.getElementById("grammarInput").value;
  const input_string = document.getElementById("tokenInput").value;

  const res = await fetch("/api/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ grammar, input_string })
  });
  const data = await res.json();
  if (!data.ok) {
    alert("Grammar Error: " + data.error);
    return;
  }

  currentData = data;
  currentStepIdx = -1;

  const warnBox = document.getElementById("warningBox");
  if (data.warnings && data.warnings.length > 0) {
    warnBox.classList.remove("hidden");
    warnBox.innerHTML = "<strong>⚠️ Grammar Warnings:</strong><br>" + data.warnings.join("<br>");
  } else {
    warnBox.classList.add("hidden");
  }

  renderFirstFollow(data);
  renderLL1Table(data);
  resetParse();
}

function renderFirstFollow(data) {
  const tbody = document.querySelector("#ffTable tbody");
  tbody.innerHTML = "";
  const nts = data.grammar.non_terminals;

  nts.forEach(nt => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td><strong>${nt}</strong></td>
      <td><code>{ ${data.first_follow.first[nt].join(", ")} }</code></td>
      <td><code>{ ${data.first_follow.follow[nt].join(", ")} }</code></td>
    `;
    tr.onclick = () => {
      const fExp = data.first_follow.first_explanations[nt] || [];
      const flExp = data.first_follow.follow_explanations[nt] || [];
      const html = `
        <h3>Derivation for Non-Terminal <code>${nt}</code></h3>
        <p><strong>FIRST(${nt}):</strong></p>
        <ul>${fExp.map(x => `<li>${x}</li>`).join("") || "<li>Directly derived from terminals.</li>"}</ul>
        <p style="margin-top:8px;"><strong>FOLLOW(${nt}):</strong></p>
        <ul>${flExp.map(x => `<li>${x}</li>`).join("") || "<li>No outer context rules triggered.</li>"}</ul>
      `;
      document.getElementById("ffExplanationBox").innerHTML = html;
      speakText(`FIRST of ${nt} is ${data.first_follow.first[nt].join(", ")}. FOLLOW of ${nt} is ${data.first_follow.follow[nt].join(", ")}.`, true);
    };
    tbody.appendChild(tr);
  });
}

function renderLL1Table(data) {
  const thead = document.querySelector("#ll1Table thead");
  const tbody = document.querySelector("#ll1Table tbody");
  const cols = data.ll1.columns;
  const nts = data.grammar.non_terminals;

  thead.innerHTML = `<tr><th>NT \ Lookahead</th>${cols.map(c => `<th>${c}</th>`).join("")}</tr>`;
  tbody.innerHTML = "";

  nts.forEach(nt => {
    const tr = document.createElement("tr");
    let rowHtml = `<th>${nt}</th>`;
    cols.forEach(col => {
      const entries = data.ll1.table[nt][col] || [];
      const cls = entries.length > 1 ? "cell-conflict" : "";
      rowHtml += `<td id="cell-${CSS.escape(nt)}-${CSS.escape(col)}" class="${cls}">${entries.join("<br>") || "—"}</td>`;
    });
    tr.innerHTML = rowHtml;
    tbody.appendChild(tr);
  });
}

function resetParse() {
  stopPlay();
  if (!currentData) return;
  currentStepIdx = -1;
  clearTableHighlights();
  document.getElementById("ll1PoppedDisplay").textContent = "—";
  document.getElementById("ll1PushedDisplay").textContent = currentData.grammar.start_symbol;
  renderStack(["$", currentData.grammar.start_symbol]);
  document.getElementById("remainingInputDisplay").textContent = document.getElementById("tokenInput").value + " $";
  document.getElementById("liveBanner").innerHTML = "Initialized stack with <code>$</code> and start symbol <code>" + currentData.grammar.start_symbol + "</code>. Click <strong>Next</strong> or <strong>Auto-Play</strong>.";
  renderTraceList();
  renderParseTree(-1);
}

function nextStep() {
  if (!currentData) return;
  if (currentStepIdx < currentData.simulation.steps.length - 1) {
    currentStepIdx++;
    applyStep(currentStepIdx);
  } else {
    stopPlay();
  }
}

function prevStep() {
  stopPlay();
  if (!currentData) return;
  if (currentStepIdx > 0) {
    currentStepIdx--;
    applyStep(currentStepIdx);
  } else {
    resetParse();
  }
}

function togglePlay() {
  if (playTimer) {
    stopPlay();
  } else {
    document.getElementById("playBtn").textContent = "⏸ Pause";
    playTimer = setInterval(() => {
      if (currentStepIdx < currentData.simulation.steps.length - 1) {
        nextStep();
      } else {
        stopPlay();
      }
    }, 1550);
  }
}

function stopPlay() {
  if (playTimer) {
    clearInterval(playTimer);
    playTimer = null;
  }
  const btn = document.getElementById("playBtn");
  if (btn) btn.textContent = "▶ Auto-Play";
}

function clearTableHighlights() {
  document.querySelectorAll(".cell-active").forEach(el => el.classList.remove("cell-active"));
}

function applyStep(idx) {
  const step = currentData.simulation.steps[idx];
  clearTableHighlights();

  if (step.highlight_cell) {
    const cellId = `cell-${CSS.escape(step.highlight_cell.row)}-${CSS.escape(step.highlight_cell.col)}`;
    const cell = document.getElementById(cellId);
    if (cell) cell.classList.add("cell-active");
  }

  document.getElementById("ll1PoppedDisplay").textContent = (step.popped && step.popped.length) ? step.popped.join(" ") : "—";
  document.getElementById("ll1PushedDisplay").textContent = (step.pushed && step.pushed.length) ? step.pushed.join(" ") : "—";

  renderStack(step.stack);
  document.getElementById("remainingInputDisplay").textContent = step.input || "$";
  const expText = getStepExplanation(step);
  document.getElementById("liveBanner").innerHTML = `<strong>Step ${step.step} [${step.action_type}]:</strong> ${expText}`;

  renderTraceList();
  renderParseTree(idx);
  speakText(expText);
}

function renderStack(stackArr) {
  const container = document.getElementById("stackContainer");
  container.innerHTML = "";
  stackArr.forEach((sym, i) => {
    const div = document.createElement("div");
    div.className = "stack-item" + (i === stackArr.length - 1 ? " top" : "");
    div.textContent = sym;
    container.appendChild(div);
  });
}

function renderTraceList() {
  const list = document.getElementById("traceList");
  list.innerHTML = "";
  currentData.simulation.steps.forEach((st, idx) => {
    const div = document.createElement("div");
    div.className = "trace-item" + (idx === currentStepIdx ? " active" : "");
    div.innerHTML = `<strong>#${st.step}</strong> | Stack: <code>[${st.stack.join(" ")}]</code> | Action: <strong>${st.rule}</strong>`;
    div.onclick = () => {
      stopPlay();
      currentStepIdx = idx;
      applyStep(idx);
    };
    list.appendChild(div);
  });
}

function renderParseTree(upToStepIdx) {
  const svg = document.getElementById("parseTreeSvg");
  svg.innerHTML = "";
  if (!currentData) return;

  const nodes = [Object.assign({}, currentData.simulation.root, { children: [] })];
  const nodeMap = { [nodes[0].id]: nodes[0] };

  for (let i = 0; i <= upToStepIdx; i++) {
    const step = currentData.simulation.steps[i];
    (step.new_nodes || []).forEach(n => {
      const copy = Object.assign({}, n, { children: [] });
      nodes.push(copy);
      nodeMap[copy.id] = copy;
      if (nodeMap[copy.parent]) {
        nodeMap[copy.parent].children.push(copy);
      }
    });
  }

  let leafX = 50;
  const xSpacing = 68;
  const ySpacing = 68;

  function layout(node, depth) {
    node.y = 36 + depth * ySpacing;
    if (!node.children || node.children.length === 0) {
      node.x = leafX;
      leafX += xSpacing;
    } else {
      node.children.forEach(c => layout(c, depth + 1));
      const firstX = node.children[0].x;
      const lastX = node.children[node.children.length - 1].x;
      node.x = (firstX + lastX) / 2;
    }
  }

  layout(nodes[0], 0);
  const width = Math.max(760, leafX + 60);
  svg.setAttribute("viewBox", `0 0 ${width} 360`);

  nodes.forEach(n => {
    (n.children || []).forEach(c => {
      const line = document.createElementNS("http://www.w3.org/2000/svg", "line");
      line.setAttribute("x1", n.x);
      line.setAttribute("y1", n.y);
      line.setAttribute("x2", c.x);
      line.setAttribute("y2", c.y);
      line.setAttribute("stroke", "#64748b");
      line.setAttribute("stroke-width", "2");
      svg.appendChild(line);
    });
  });

  nodes.forEach(n => {
    const g = document.createElementNS("http://www.w3.org/2000/svg", "g");
    const circle = document.createElementNS("http://www.w3.org/2000/svg", "circle");
    circle.setAttribute("cx", n.x);
    circle.setAttribute("cy", n.y);
    circle.setAttribute("r", "18");
    circle.setAttribute("fill", n.is_terminal ? "#0d9488" : "#2563eb");
    circle.setAttribute("stroke", "#e2e8f0");
    circle.setAttribute("stroke-width", "1.5");

    const text = document.createElementNS("http://www.w3.org/2000/svg", "text");
    text.setAttribute("x", n.x);
    text.setAttribute("y", n.y + 5);
    text.setAttribute("text-anchor", "middle");
    text.setAttribute("fill", "#ffffff");
    text.setAttribute("font-size", "12");
    text.setAttribute("font-family", "monospace");
    text.setAttribute("font-weight", "bold");
    text.textContent = n.label;

    g.appendChild(circle);
    g.appendChild(text);
    svg.appendChild(g);
  });
}

// OPP Video Animation Functions
async function runOpp() {
  stopOppPlay();
  const opp_input = document.getElementById("oppInput").value;
  const res = await fetch("/api/opp", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ opp_input })
  });
  const data = await res.json();
  if (!data.ok) {
    alert("OPP Error: " + data.error);
    return;
  }
  oppData = data.opp;
  oppStepIdx = 0;

  const tbl = document.getElementById("oppMatrixTable");
  const ops = oppData.operators;
  let html = `<thead><tr><th>Stack \ Input</th>${ops.map(o => `<th>${o}</th>`).join("")}</tr></thead><tbody>`;
  ops.forEach(r => {
    html += `<tr><th>${r}</th>${ops.map(c => `<td id="opp-cell-${CSS.escape(r)}-${CSS.escape(c)}"><strong>${oppData.table[r][c] || "—"}</strong></td>`).join("")}</tr>`;
  });
  html += "</tbody>";
  tbl.innerHTML = html;

  const scrubber = document.getElementById("oppScrubber");
  scrubber.max = Math.max(0, oppData.steps.length - 1);
  scrubber.value = 0;

  applyOppStep(0);
}

function oppReset() {
  stopOppPlay();
  if (!oppData) return;
  oppStepIdx = 0;
  document.getElementById("oppScrubber").value = 0;
  applyOppStep(0);
}

function oppNext() {
  if (!oppData) return;
  if (oppStepIdx < oppData.steps.length - 1) {
    oppStepIdx++;
    document.getElementById("oppScrubber").value = oppStepIdx;
    applyOppStep(oppStepIdx);
  } else {
    stopOppPlay();
  }
}

function oppPrev() {
  stopOppPlay();
  if (!oppData) return;
  if (oppStepIdx > 0) {
    oppStepIdx--;
    document.getElementById("oppScrubber").value = oppStepIdx;
    applyOppStep(oppStepIdx);
  }
}

function scrubOpp(val) {
  stopOppPlay();
  if (!oppData) return;
  oppStepIdx = parseInt(val, 10) || 0;
  applyOppStep(oppStepIdx);
}

function toggleOppPlay() {
  if (oppPlayTimer) {
    stopOppPlay();
  } else {
    if (!oppData || oppData.steps.length === 0) return;
    if (oppStepIdx >= oppData.steps.length - 1) {
      oppStepIdx = 0;
    }
    document.getElementById("oppPlayBtn").textContent = "⏸ Pause Video";
    const speed = parseInt(document.getElementById("oppSpeedSelect").value, 10) || 1600;
    applyOppStep(oppStepIdx);
    oppPlayTimer = setInterval(() => {
      if (oppStepIdx < oppData.steps.length - 1) {
        oppStepIdx++;
        document.getElementById("oppScrubber").value = oppStepIdx;
        applyOppStep(oppStepIdx);
      } else {
        stopOppPlay();
      }
    }, speed);
  }
}

function stopOppPlay() {
  if (oppPlayTimer) {
    clearInterval(oppPlayTimer);
    oppPlayTimer = null;
  }
  const btn = document.getElementById("oppPlayBtn");
  if (btn) btn.textContent = "▶ Play Video";
}

function applyOppStep(idx) {
  const st = oppData.steps[idx];
  const expText = getStepExplanation(st);
  document.getElementById("oppTimeLabel").textContent = `Frame ${idx + 1} / ${oppData.steps.length}`;
  document.getElementById("oppBanner").innerHTML = `<strong>Step ${st.step} [${st.action}]:</strong> ${expText}`;

  document.getElementById("oppPoppedDisplay").textContent = (st.popped && st.popped.length) ? st.popped.join(" ") : "—";
  document.getElementById("oppPushedDisplay").textContent = (st.pushed && st.pushed.length) ? st.pushed.join(" ") : "—";

  document.querySelectorAll("#oppMatrixTable .cell-active").forEach(el => el.classList.remove("cell-active"));
  if (st.matrix_cell) {
    const cell = document.getElementById(`opp-cell-${CSS.escape(st.matrix_cell.row)}-${CSS.escape(st.matrix_cell.col)}`);
    if (cell) cell.classList.add("cell-active");
  }

  document.getElementById("oppRelationBadge").textContent = st.relation || "—";
  const actBadge = document.getElementById("oppActionBadge");
  actBadge.textContent = st.action;
  actBadge.className = "action-badge " + (st.action_kind ? st.action_kind.toLowerCase() : "");

  const remTokens = (st.input || "$").trim().split(/\s+/);
  const tapeEl = document.getElementById("oppInputTape");
  tapeEl.innerHTML = remTokens.map((tok, i) => `<span class="tape-tok ${i === 0 ? "lookahead" : ""}">${tok}</span>`).join("");

  const stackBox = document.getElementById("oppStackContainer");
  stackBox.innerHTML = "";
  st.stack.forEach((sym, i) => {
    const div = document.createElement("div");
    const isTop = i === st.stack.length - 1;
    const isReduced = st.action_kind === "REDUCE" && isTop;
    div.className = "stack-item" + (isTop ? " top" : "") + (isReduced ? " handle-pop" : "");
    div.textContent = sym;
    stackBox.appendChild(div);
  });

  const log = document.getElementById("oppStepsLog");
  log.innerHTML = oppData.steps.map((s, i) => `
    <div class="trace-item ${i === idx ? "active" : ""}" onclick="scrubOpp(${i})">
      <strong>#${s.step}</strong> | Stack: <code>[${s.stack.join(" ")}]</code> | Rel: <code>${s.relation}</code> | <strong>${s.action}</strong>
    </div>
  `).join("");

  speakText(expText);
}

window.addEventListener("DOMContentLoaded", () => {
  renderGuideTexts();
  analyzeGrammar();
  runOpp();
});
