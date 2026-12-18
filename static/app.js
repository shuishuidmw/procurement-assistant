/* 通用设备采购助手 - 前端逻辑 */

const $ = (id) => document.getElementById(id);

const els = {
  messages: $('messages'),
  input: $('userInput'),
  send: $('sendBtn'),
  quick: $('quickReplies'),
  profileList: $('profileList'),
  progressBar: $('progressBar'),
  progressPct: $('progressPct'),
  gen: $('genBtn'),
  reset: $('resetBtn'),
  badge: $('modeBadge'),
  newChat: $('newChatBtn'),
  convList: $('conversationList'),
  convCount: $('convCount'),
  confirmModal: $('confirmModal'),
  confirmTitle: $('confirmTitle'),
  confirmMessage: $('confirmMessage'),
  confirmOk: $('confirmOk'),
  confirmCancel: $('confirmCancel'),
  alertModal: $('alertModal'),
  alertTitle: $('alertTitle'),
  alertMessage: $('alertMessage'),
  alertOk: $('alertOk'),
};

/* ---------- 自定义对话框 ---------- */
function showAlert(title, messageHtml) {
  els.alertTitle.textContent = title;
  els.alertMessage.innerHTML = messageHtml;
  els.alertModal.classList.remove('hidden');
}

function askConfirm(title, message, okText) {
  els.confirmTitle.textContent = title;
  els.confirmMessage.textContent = message;
  els.confirmOk.textContent = okText || '确认删除';
  els.confirmModal.classList.remove('hidden');
  return new Promise((resolve) => {
    function done(result) {
      els.confirmModal.classList.add('hidden');
      els.confirmOk.removeEventListener('click', onOk);
      els.confirmCancel.removeEventListener('click', onCancel);
      els.confirmModal.removeEventListener('click', onBackdrop);
      document.removeEventListener('keydown', onKey);
      resolve(result);
    }
    function onOk() { done(true); }
    function onCancel() { done(false); }
    function onBackdrop(e) { if (e.target === els.confirmModal) done(false); }
    function onKey(e) { if (e.key === 'Escape') done(false); }
    els.confirmOk.addEventListener('click', onOk);
    els.confirmCancel.addEventListener('click', onCancel);
    els.confirmModal.addEventListener('click', onBackdrop);
    document.addEventListener('keydown', onKey);
  });
}

function initDialogButtons() {
  els.alertOk.addEventListener('click', () => els.alertModal.classList.add('hidden'));
  els.alertModal.addEventListener('click', (e) => { if (e.target === els.alertModal) els.alertModal.classList.add('hidden'); });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && !els.alertModal.classList.contains('hidden')) els.alertModal.classList.add('hidden');
  });
}

const PROFILE_FIELDS = [
  ['room_size', '采购品类'],
  ['capacity', '关键规格'],
  ['usage', '使用场景'],
  ['equipment_types', '采购清单'],
  ['budget', '预算范围'],
  ['rooms_count', '采购数量'],
  ['special', '交付及其他要求'],
];

const QUICK = {
  room_size: ['办公设备', '教学设备', '实验设备', 'IT设备', '会议设备', '其他设备'],
  capacity: ['小型（10人及以下）', '中型（11–20人）', '大型（21人及以上）'],
  meetingUsage: ['本地投屏开会', '远程视频会议', '培训或报告'],
  usage: ['日常办公', '教学培训', '科研实验'],
  equipment_types: ['笔记本电脑', '显示器', '打印机', '实验仪器', '教学设备', '其他设备'],
  budget: ['总预算1万元以内', '总预算2–3万元', '预算待定'],
  rooms: ['1间', '2间', '3间', '房间数待定'],
  rooms_count: ['1台', '2台', '10台', '20台', '数量待定'],
  special: ['需要无线投屏', '设备可移动', '无特殊要求'],
};

// AI 正文问题的关键词 -> 对应字段，用于流式过程中即时切换快捷选项
const QUESTION_HINTS = [
  ['capacity', /多少人|几人|人数|容纳|坐几位/],
  ['usage', /用来做什么|主要用途|使用场景|什么场景|主要用于/],
  ['room_size', /采购什么|采购品类|哪类产品/],
  ['equipment_types', /哪类设备|哪些设备|需要什么设备|设备类型|配备/],
  ['budget', /预算|多少钱|万元的预算|经费|费用/],
  ['rooms', /几间|多少间/],
  ['rooms_count', /几台|多少台|采购数量|数量是多少/],
  ['special', /特殊要求|其他要求|国产|无线|移动|无障碍|兼容/],
];

const WELCOME = '您好，我是设备采购助手。您想采购哪类设备？';

const state = {
  sessionId: null,
  messages: [],
  profile: null,
  plan: null,
  busy: false,
  activeTier: 'mid',
  conversations: [],
  activeId: null,
};

/* ---------- 工具 ---------- */
function escapeHtml(s) {
  return String(s ?? '').replace(/以上价格为\s*2024\s*[-–—至]\s*2025年高校采购市场参考区间，?\s*最终以实际询价和招标结果为准[。！!]*/g, '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

function inline(s) {
  return escapeHtml(s)
    .replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>')
    .replace(/`(.+?)`/g, '<code>$1</code>');
}

// 兼容旧对话中的 DeepSeek 标记（半角、全角竖线以及带空格的写法）。
const TOOL_TAG = /<\s*\/?\s*(?:[|｜∣\s]*DSML\b|[|｜∣\s]*(?:tool_calls?|function_calls?|tool[▁_]calls?[▁_]begin)\b)/i;
const TOOL_END = /<\s*\/\s*(?:[|｜∣\s]*DSML[|｜∣\s]*)?(?:calls|function_calls?|tool_calls?)\s*>/gi;
const WAITING_FOR_SEARCH = /(?:查询|查找|查一?下|查一查|检索|核对|搜索).{0,90}(?:稍[等候]|请耐心等待)[。！!.…\s]*$/;
const UNFINISHED_REPLY = '这次回复没有完成。可以重新回答，继续使用已填写的采购需求。';

function assistantText(raw, streaming = false) {
  let text = raw.split(/<\s*meta\s*>/i, 1)[0];
  // 在任意分片边界隐藏尚未完整的标签，保留最终正文里的普通比较符。
  if (streaming) text = text.replace(/<[^<>]*$/, '');
  if (TOOL_TAG.test(text)) {
    // 调用前的“请稍等”仅是引导语；只保留调用结束后的实际答复。
    const closingTags = [...text.matchAll(TOOL_END)];
    const last = closingTags[closingTags.length - 1];
    text = last ? text.slice(last.index + last[0].length) : '';
    if (TOOL_TAG.test(text)) text = '';
  }
  return text.trim();
}

function confirmedBudget(question, content) {
  if (question?.role !== 'assistant' || question.content.trim() !== '这次采购的总预算是多少？') return false;
  return question.quickReplies?.includes(content) || /^(?:总预算|预算)?\s*(?:约|不超过|最多)?\s*[￥¥]?\s*\d[\d.,，]*\s*(?:万|千|元)?\s*(?:[-–—~～至到]\s*\d[\d.,，]*\s*)?(?:万元?|千元?|元)(?:左右|以内|以下|以上)?$/.test(content);
}

function cleanSavedMessage(message) {
  if (message.role !== 'assistant') return message;
  const content = assistantText(String(message.content || ''));
  if (message.failed) {
    const detail = content.replace(/^本次未能完成回复。\s*(?=本次回复未生成完整|模型未能整理)/, '');
    return detail === message.content ? message : { ...message, content: detail };
  }
  if (/多少人|几人|容纳多少/.test(content) && /[?？]/.test(content) &&
      Array.isArray(message.quickReplies) && message.quickReplies.some(s => /(?:小型|中型|大型).*?(投屏|会议|培训)/.test(s))) {
    return { ...message, content: '这间会议室通常有多少人同时使用？', quickReplies: QUICK.capacity };
  }
  if (!content || WAITING_FOR_SEARCH.test(content)) {
    return { role: 'assistant', content: UNFINISHED_REPLY, failed: true };
  }
  return content === message.content ? message : { role: 'assistant', content };
}

function scrollBottom() {
  els.messages.scrollTop = els.messages.scrollHeight;
}

function isEmpty(v) {
  return v === null || v === undefined || v === '' || v === '未知' || (Array.isArray(v) && v.length === 0);
}


/* ---------- 消息渲染 ---------- */
function addMessage(role, text) {
  const wrap = document.createElement('div');
  wrap.className = 'msg ' + role;
  const avatar = document.createElement('div');
  avatar.className = 'avatar';
  avatar.textContent = role === 'assistant' ? 'AI' : '我';
  const bubble = document.createElement('div');
  bubble.className = 'bubble';
  bubble.innerHTML = inline(text);
  wrap.appendChild(avatar);
  wrap.appendChild(bubble);
  els.messages.appendChild(wrap);
  scrollBottom();
  return bubble;
}

/* ---------- 侧栏 ---------- */
function renderProfile(profile) {
  const p = profile || {};
  let done = 0;
  els.profileList.innerHTML = PROFILE_FIELDS.map(([key, label]) => {
    let v = p[key];
    const ok = !isEmpty(v);
    if (ok) done++;
    const val = Array.isArray(v) ? v.join('、') : (v || '');
    return `<button class="pf-row pf-edit" type="button" data-edit="${key}" aria-label="编辑${label}">
      <span class="pf-dot ${ok ? 'done' : 'todo'}">${ok ? '✓' : ''}</span>
      <span class="pf-label">${label}</span>
      <span class="pf-value ${ok ? '' : 'todo'}">${ok ? escapeHtml(val) : '待确认'}</span>
      <span class="pf-pencil" aria-hidden="true">✎</span>
    </button>`;
  }).join('');
  const pct = Math.round(done / PROFILE_FIELDS.length * 100);
  els.progressBar.style.width = pct + '%';
  els.progressPct.textContent = pct + '%';
  els.progressPct.title = `已确认 ${done}/${PROFILE_FIELDS.length} 项`;

}

function setChips(chips) {
  els.quick.innerHTML = chips.map((c) => `<button class="chip" data-text="${escapeHtml(c)}">${escapeHtml(c)}</button>`).join('');
}

function repliesForMessage(message) {
  if (!message) return QUICK.room_size;
  if (Array.isArray(message.quickReplies)) return message.quickReplies;
  // 旧对话和演示模式没有随回复保存的选项，按实际提问补全。
  const question = message.content.split(/[。！\n]/).filter(s => /[?？]|请问/.test(s)).join(' ');
  const meeting = /会议|投屏开会/.test(message.content);
  const field = QUESTION_HINTS.find(([, pattern]) => pattern.test(question))?.[0];
  return QUICK[field === 'usage' && meeting ? 'meetingUsage' : field] || [];
}

function refreshChips() {
  const last = state.messages[state.messages.length - 1];
  if (last?.failed && state.messages[state.messages.length - 2]?.role === 'user') {
    els.quick.innerHTML = '<button type="button" class="chip" data-retry>重新回答</button>';
    return;
  }
  const lastReply = [...state.messages].reverse().find(m => m.role === 'assistant');
  setChips(lastReply || !state.messages.length ? repliesForMessage(lastReply) : []);
}

function missingKeys(profile) {
  const p = profile || {};
  return PROFILE_FIELDS.map(([k]) => k).filter((k) => isEmpty(p[k]));
}

/* ---------- 方案导出与本地持久化 ---------- */
function pad2(n) { return String(n).padStart(2, '0'); }

function formatTime(d) {
  return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
}

function fileStamp(d) {
  return String(d.getFullYear()) + pad2(d.getMonth() + 1) + pad2(d.getDate()) + '_' + pad2(d.getHours()) + pad2(d.getMinutes());
}

function tierName(t, level) {
  const lv = level || t.level;
  const fixed = { low: '经济实用型', mid: '标准主流型', high: '高端专业型' }[lv];
  // 名称与档位冲突时以固定档名为准，避免出现重复标签
  if (fixed && (!t.name || t.name !== fixed)) return fixed;
  return t.name || fixed || lv || '方案';
}

// 将 AI 返回的 tiers 规范为严格 low / mid / high 三档，去重并按固定顺序排列
function normalizeTiers(tiers) {
  const byLevel = { low: null, mid: null, high: null };
  const fallback = [];
  (Array.isArray(tiers) ? tiers : []).forEach((t) => {
    if (!t || typeof t !== 'object') return;
    const lv = t.level;
    if (lv === 'low' || lv === 'mid' || lv === 'high') {
      if (!byLevel[lv]) byLevel[lv] = t;
    } else {
      fallback.push(t);
    }
  });
  // 缺失档位用未归类的档位补齐，仍不足则用占位，保证恰好三档
  ['low', 'mid', 'high'].forEach((lv) => {
    if (!byLevel[lv] && fallback.length) byLevel[lv] = { ...fallback.shift(), level: lv };
  });
  return ['low', 'mid', 'high'].map((lv) => byLevel[lv] || {
    level: lv, name: { low: '经济实用型', mid: '标准主流型', high: '高端专业型' }[lv],
    budget: '—', total: '—', scenario: '暂无该档位数据，可点击下方按钮重新生成。',
    items: [], pros: '—', cons: '—',
  });
}

function buildExportHTML() {
  const plan = state.plan;
  const profile = state.profile || {};
  const ts = formatTime(new Date());
  const profileRows = PROFILE_FIELDS.filter(([k]) => !isEmpty(profile[k])).map(([k, label]) => {
    const v = profile[k];
    const val = Array.isArray(v) ? v.join('、') : v;
    return `<tr><th>${label}</th><td>${escapeHtml(val)}</td></tr>`;
  }).join('');

  const tierHtml = normalizeTiers(plan.tiers).map((t, i) => {
    const rows = (t.items || []).map((it) => `
      <tr>
        <td>${escapeHtml(it.category || '')}</td>
        <td>${escapeHtml(it.name || '')}</td>
        <td>${escapeHtml(it.spec || '')}</td>
        <td style="text-align:center">${escapeHtml(it.qty ?? 1)}</td>
        <td>${escapeHtml(it.price || '')}</td>
        <td>${escapeHtml(it.reason || '')}</td>
      </tr>`).join('');
    return `
      <h3>${i + 1}. ${escapeHtml(tierName(t))}</h3>
      <p class="meta"><b>参考预算：</b>${escapeHtml(t.budget || '—')}　　<b>合计：</b>${escapeHtml(t.total || '—')}</p>
      <p>${escapeHtml(t.scenario || '')}</p>
      <table>
        <thead><tr><th>类别</th><th>设备名称</th><th>规格建议</th><th>数量</th><th>参考单价</th><th>说明</th></tr></thead>
        <tbody>${rows}</tbody>
      </table>
      <p class="pc"><b>优势：</b>${escapeHtml(t.pros || '')}　　<b>局限：</b>${escapeHtml(t.cons || '')}</p>`;
  }).join('');

  return `<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="UTF-8"><title>设备采购建议清单</title>
<style>
/* A4 纸张 210mm×297mm = 595.3pt×841.9pt；页边距采用 Word「普通」：上下2.54cm(72pt)、左右3.17cm(90pt) */
@page { size: A4; size: 210mm 297mm; margin: 2.54cm 3.17cm 2.54cm 3.17cm; }
@page WordSection1 { size: 595.3pt 841.9pt; margin: 72pt 90pt 72pt 90pt; }
div.WordSection1 { page: WordSection1; }
body{margin:0;padding:0;font-family:"Microsoft YaHei","PingFang SC",sans-serif;color:#1f2937;line-height:1.7;font-size:12pt;}
h1{font-size:20pt;color:#1e3a8a;border-bottom:3px solid #2563eb;padding-bottom:10px;margin:0 0 8px;}
h2{font-size:14pt;color:#1e3a8a;margin-top:22px;border-left:4px solid #2563eb;padding-left:9px;}
h3{font-size:12.5pt;color:#1e40af;margin:18px 0 8px;}
p{margin:6px 0;font-size:11pt;}
.sub{color:#64748b;font-size:10pt;}
table{border-collapse:collapse;width:100%;margin:10px 0 14px;font-size:10pt;}
th,td{border:1px solid #cbd5e1;padding:6px 8px;text-align:left;vertical-align:top;}
th{background:#eef2ff;color:#334155;white-space:nowrap;}
.meta,.pc{background:#f8fafc;padding:8px 10px;border-radius:6px;}
ul{font-size:10pt;color:#475569;}
.foot{margin-top:24px;padding-top:12px;border-top:1px solid #e2e8f0;color:#94a3b8;font-size:9pt;}
</style></head><body>
<div class="WordSection1">
<h1>设备采购建议清单</h1>
<p class="sub">生成时间：${ts}　|　本文件由设备采购助手生成，可离线保存</p>
<h2>一、需求摘要</h2>
<table>${profileRows || '<tr><td>暂无确认的需求信息</td></tr>'}</table>
<p>${escapeHtml(plan.summary || '')}</p>
<h2>二、分档采购建议</h2>
${tierHtml}
<h2>三、综合建议</h2>
<p>${escapeHtml(plan.recommendation || '')}</p>
<h2>四、采购提示</h2>
<ul>${(plan.tips || []).map((t) => `<li>${escapeHtml(t)}</li>`).join('')}</ul>
</div>
</body></html>`;
}

function buildExportMarkdown() {
  const plan = state.plan;
  const profile = state.profile || {};
  const L = [];
  L.push('# 设备采购建议清单');
  L.push('');
  L.push('> 生成时间：' + formatTime(new Date()));
  L.push('');
  L.push('## 一、需求摘要');
  L.push('');
  L.push('| 项目 | 内容 |');
  L.push('| --- | --- |');
  PROFILE_FIELDS.forEach(([k, label]) => {
    if (isEmpty(profile[k])) return;
    const v = profile[k];
    L.push('| ' + label + ' | ' + (Array.isArray(v) ? v.join('、') : v) + ' |');
  });
  L.push('');
  L.push(plan.summary || '');
  L.push('');
  L.push('## 二、分档采购建议');
  L.push('');
  normalizeTiers(plan.tiers).forEach((t, i) => {
    L.push('### ' + (i + 1) + '. ' + tierName(t));
    L.push('');
    L.push('- **参考预算**：' + (t.budget || '—') + '　**合计**：' + (t.total || '—'));
    L.push('- **适用场景**：' + (t.scenario || ''));
    L.push('');
    L.push('| 类别 | 设备名称 | 规格建议 | 数量 | 参考单价 | 说明 |');
    L.push('| --- | --- | --- | --- | --- | --- |');
    (t.items || []).forEach((it) => {
      L.push('| ' + (it.category || '') + ' | ' + (it.name || '') + ' | ' + (it.spec || '') + ' | ' + (it.qty ?? 1) + ' | ' + (it.price || '') + ' | ' + (it.reason || '') + ' |');
    });
    L.push('');
    L.push('- **优势**：' + (t.pros || ''));
    L.push('- **局限**：' + (t.cons || ''));
    L.push('');
  });
  L.push('## 三、综合建议');
  L.push('');
  L.push(plan.recommendation || '');
  L.push('');
  L.push('## 四、采购提示');
  L.push('');
  (plan.tips || []).forEach((t) => L.push('- ' + t));
  L.push('');
  L.push('---');
  L.push('');
  return L.join('\n');
}

function downloadBlob(content, filename, mime) {
  const blob = new Blob(['\ufeff' + content], { type: mime + ';charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

function handleExport(fmt) {
  if (!state.plan) return;
  const stamp = fileStamp(new Date());
  if (fmt === 'word') {
    downloadBlob(buildExportHTML(), '设备采购方案_' + stamp + '.doc', 'application/msword');
  } else if (fmt === 'md') {
    downloadBlob(buildExportMarkdown(), '设备采购方案_' + stamp + '.md', 'text/markdown');
  } else if (fmt === 'pdf') {
    const w = window.open('', '_blank');
    if (!w) { showAlert('无法打开打印窗口', '<p class="tip" style="margin-top:0;border-top:none;padding-top:0">请允许浏览器弹出新窗口后重试。</p>'); return; }
    w.document.write(buildExportHTML());
    w.document.close();
    setTimeout(() => w.print(), 500);
  }
}

const STORE_KEY = 'procurement_conversations_v1';
const LEGACY_KEY = 'procurement_state_v1';
const MAX_CONVERSATIONS = 50;

function newId() {
  return 'c' + Date.now().toString(36) + Math.random().toString(36).slice(2, 6);
}

function makeTitle(messages) {
  const first = (messages || []).find((m) => m.role === 'user');
  if (!first) return '新对话';
  const t = String(first.content || '').replace(/\s+/g, ' ').trim();
  return t.length > 14 ? t.slice(0, 14) + '…' : (t || '新对话');
}

function syncCurrent() {
  let c = state.conversations.find((x) => x.id === state.activeId);
  if (!c) {
    c = { id: state.activeId || newId(), sessionId: state.sessionId, title: '新对话', messages: [], profile: null, plan: null, activeTier: 'mid', createdAt: Date.now(), updatedAt: Date.now() };
    state.activeId = c.id;
    state.conversations.unshift(c);
  }
  c.sessionId = state.sessionId;
  c.messages = state.messages;
  c.profile = state.profile;
  c.plan = state.plan;
  c.activeTier = state.activeTier;
  c.title = makeTitle(state.messages);
  c.updatedAt = Date.now();
}

function persist() {
  syncCurrent();
  try {
    localStorage.setItem(STORE_KEY, JSON.stringify({ conversations: state.conversations, activeId: state.activeId }));
  } catch (e) { /* 隐私模式下可能不可写，忽略 */ }
}

function renderMessages() {
  els.messages.innerHTML = '';
  addMessage('assistant', WELCOME);
  state.messages.forEach((m) => addMessage(m.role, m.content));
  if (state.plan) renderPlan(state.plan);
  renderProfile(state.profile || {});
  refreshChips();
  scrollBottom();
}

function renderConversationList() {
  els.convCount.textContent = state.conversations.length + ' / ' + MAX_CONVERSATIONS;
  els.convCount.classList.toggle('at-limit', state.conversations.length >= MAX_CONVERSATIONS);
  els.newChat.disabled = state.busy || state.conversations.length >= MAX_CONVERSATIONS;
  els.newChat.textContent = state.conversations.length >= MAX_CONVERSATIONS ? '已达上限（' + MAX_CONVERSATIONS + ' 个）' : '+ 创建新对话';
  els.convList.innerHTML = state.conversations.map((c) => {
    const active = c.id === state.activeId;
    const d = new Date(c.updatedAt || Date.now());
    const time = pad2(d.getMonth() + 1) + '/' + pad2(d.getDate()) + ' ' + pad2(d.getHours()) + ':' + pad2(d.getMinutes());
    return `<div class="conv-item ${active ? 'active' : ''}" data-id="${escapeHtml(c.id)}">
      <div class="conv-main">
        <div class="conv-title">${escapeHtml(c.title || '新对话')}</div>
        <div class="conv-time">${time}</div>
      </div>
      <button class="conv-del" data-del="${escapeHtml(c.id)}" title="删除对话">×</button>
    </div>`;
  }).join('');
}

function switchConversation(id) {
  if (state.busy || id === state.activeId) return;
  const c = state.conversations.find((x) => x.id === id);
  if (!c) return;
  syncCurrent();
  state.activeId = c.id;
  state.sessionId = c.sessionId || ('s' + Math.random().toString(36).slice(2));
  c.sessionId = state.sessionId;
  sessionStorage.setItem('procurementSession', state.sessionId);
  state.messages = c.messages || [];
  state.profile = c.profile || null;
  state.plan = c.plan || null;
  state.activeTier = c.activeTier || 'mid';
  renderMessages();
  renderConversationList();
  persist();
}

function createConversation() {
  if (state.busy) return;
  if (state.conversations.length >= MAX_CONVERSATIONS) {
    showAlert('无法创建新对话',
      '<div class="row"><span>当前对话数量</span><strong>' + state.conversations.length + ' 个</strong></div>' +
      '<div class="row"><span>数量上限</span><strong>' + MAX_CONVERSATIONS + ' 个</strong></div>' +
      '<p class="tip">请先删除一些旧对话，然后再创建新对话。</p>');
    return;
  }
  if (state.conversations.length) syncCurrent();
  const c = {
    id: newId(),
    sessionId: 's' + Math.random().toString(36).slice(2),
    title: '新对话', messages: [], profile: null, plan: null, activeTier: 'mid',
    createdAt: Date.now(), updatedAt: Date.now(),
  };
  state.conversations.unshift(c);
  state.activeId = c.id;
  state.sessionId = c.sessionId;
  sessionStorage.setItem('procurementSession', state.sessionId);
  state.messages = [];
  state.profile = null;
  state.plan = null;
  state.activeTier = 'mid';
  renderMessages();
  renderConversationList();
  persist();
  els.input.focus();
}

async function deleteConversation(id) {
  if (state.busy) return;
  if (state.conversations.length <= 1) {
    showAlert('无法删除对话', '<p class="tip" style="margin-top:0;border-top:none;padding-top:0">至少需要保留一个对话。</p>');
    return;
  }
  const idx = state.conversations.findIndex((x) => x.id === id);
  if (idx < 0) return;
  const target = state.conversations[idx];
  const ok = await askConfirm('删除对话', '确定删除「' + (target.title || '新对话') + '」吗？删除后将无法恢复。', '确认删除');
  if (!ok) return;
  state.conversations.splice(idx, 1);
  if (id === state.activeId) {
    const next = state.conversations[0];
    state.activeId = next.id;
    state.sessionId = next.sessionId || ('s' + Math.random().toString(36).slice(2));
    next.sessionId = state.sessionId;
    state.messages = next.messages || [];
    state.profile = next.profile || null;
    state.plan = next.plan || null;
    state.activeTier = next.activeTier || 'mid';
    sessionStorage.setItem('procurementSession', state.sessionId);
    renderMessages();
  }
  renderConversationList();
  persist();
}

function restore() {
  try {
    const raw = localStorage.getItem(STORE_KEY);
    let s;
    if (raw) {
      s = JSON.parse(raw);
    } else {
      const legacy = JSON.parse(localStorage.getItem(LEGACY_KEY) || 'null');
      if (!Array.isArray(legacy?.messages) || !legacy.messages.length) return false;
      const id = newId();
      s = { activeId: id, conversations: [{ ...legacy, id, title: makeTitle(legacy.messages), updatedAt: Date.now() }] };
    }
    if (!s || !Array.isArray(s.conversations) || s.conversations.length === 0) return false;
    let changed = !raw;
    for (const conversation of s.conversations) {
      conversation.messages = (conversation.messages || []).map(message => {
        const cleaned = cleanSavedMessage(message);
        if (cleaned !== message) changed = true;
        return cleaned;
      });
      const history = conversation.messages;
      const last = history.at(-1);
      if (last?.role === 'user' && !last.profileEdit) {
        history.push({ role: 'assistant', failed: true, content: '上次回复已中断，可以从这里继续。' });
        changed = true;
      }
      if (history.at(-1)?.failed && history.at(-2)?.role === 'user' &&
          confirmedBudget(history.at(-3), history.at(-2).content) && conversation.profile?.budget !== history.at(-2).content) {
        conversation.profile = { ...conversation.profile, budget: history.at(-2).content };
        changed = true;
      }
    }
    state.conversations = s.conversations;
    state.activeId = (s.activeId && s.conversations.some((c) => c.id === s.activeId)) ? s.activeId : s.conversations[0].id;
    const active = state.conversations.find((c) => c.id === state.activeId);
    state.sessionId = active.sessionId || ('s' + Math.random().toString(36).slice(2));
    active.sessionId = state.sessionId;
    sessionStorage.setItem('procurementSession', state.sessionId);
    state.messages = active.messages || [];
    state.profile = active.profile || null;
    state.plan = active.plan || null;
    state.activeTier = active.activeTier || 'mid';
    renderMessages();
    renderConversationList();
    if (changed) {
      try {
        localStorage.setItem(STORE_KEY, JSON.stringify({ conversations: state.conversations, activeId: state.activeId }));
        if (!raw) localStorage.removeItem(LEGACY_KEY);
      } catch (e) { /* 写入失败时保留原记录。 */ }
    }
    return true;
  } catch (e) { return false; }
}

/* ---------- 方案卡片 ---------- */
function renderPlan(plan) {
  if (!plan || !Array.isArray(plan.tiers) || plan.tiers.length === 0) return;
  const tiers = normalizeTiers(plan.tiers);
  if (!tiers.some((t) => t.level === state.activeTier)) {
    state.activeTier = 'mid';
  }

  const tabHtml = tiers.map((t) => {
    const name = tierName(t);
    return `<button class="tier-tab ${t.level === state.activeTier ? 'active' : ''} ${plan.recommended_level === t.level ? 'recommended' : ''}" data-level="${escapeHtml(t.level)}"><span>${escapeHtml(name)}${plan.recommended_level === t.level ? ' · 推荐' : ''}</span><strong>${escapeHtml(t.unit_total ? `单间 ${t.unit_total}｜总计 ${t.total}` : (t.total || t.budget || '预算待估'))}</strong></button>`;
  }).join('');

  const card = document.createElement('div');
  card.className = 'plan-card';
  card.id = 'planCard';

  const summary = plan.summary || '根据您确认的需求，整理出以下三档采购方案。';
  card.innerHTML = `
    <div class="plan-head">
      <div class="plan-head-row">
        <h3>设备采购建议清单</h3>
        <div class="export-actions">
          <button class="export-btn" data-fmt="word">下载 Word</button>
          <button class="export-btn" data-fmt="md">下载 Markdown</button>
          <button class="export-btn" data-fmt="pdf">打印 / 存为 PDF</button>
        </div>
      </div>
      <p>${inline(summary)}</p>
    </div>
    <div class="tier-tabs">${tabHtml}</div>
    <div class="tier-body" id="tierBody"></div>
    <div class="plan-rec"><strong>综合建议：</strong>${inline(plan.recommendation || '建议结合预算与使用场景选择。')}</div>
    <ul class="plan-tips">${(plan.tips || []).map((t) => `<li>${inline(t)}</li>`).join('')}</ul>
  `;
  els.messages.appendChild(card);

  card.querySelectorAll('.tier-tab').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.activeTier = btn.dataset.level;
      card.querySelectorAll('.tier-tab').forEach((b) => b.classList.toggle('active', b === btn));
      renderTierBody(tiers, state.activeTier);
      persist();
    });
  });
  card.querySelectorAll('.export-btn').forEach((btn) => {
    btn.addEventListener('click', () => handleExport(btn.dataset.fmt));
  });
  renderTierBody(tiers, state.activeTier);
  scrollBottom();
}

function renderTierBody(tiers, level) {
  const body = $('tierBody');
  if (!body) return;
  const tier = tiers.find((t) => t.level === level) || tiers[0];
  const items = (tier.items || []).map((it) => `
    <tr>
      <td>${escapeHtml(it.category || '')}</td>
      <td><strong>${escapeHtml(it.name || '')}</strong></td>
      <td>${escapeHtml(it.spec || '')}</td>
      <td class="num">${escapeHtml(it.qty ?? 1)}</td>
      <td class="num">${escapeHtml(it.price || '以询价为准')}</td>
      <td>${escapeHtml(it.reason || '')}</td>
    </tr>`).join('');

  body.innerHTML = `
    <div class="tier-meta">
      <span class="tag budget">方案估算：${escapeHtml(tier.budget || '—')}</span>
      <span class="tag total">${tier.unit_total ? `单间估算：${escapeHtml(tier.unit_total)}　｜　总计：${escapeHtml(tier.total || '—')}` : `合计：${escapeHtml(tier.total || '—')}`}</span>
    </div>
    <p class="tier-scenario">${escapeHtml(tier.scenario || '')}</p>
    <div class="table-wrap">
      <table>
        <thead><tr><th>类别</th><th>设备名称</th><th>规格建议</th><th>数量</th><th>参考价格</th><th>选型说明</th></tr></thead>
        <tbody>${items}</tbody>
      </table>
    </div>
    <div class="pc">
      <div class="pros"><b>优势</b>${escapeHtml(tier.pros || '')}</div>
      <div class="cons"><b>局限</b>${escapeHtml(tier.cons || '')}</div>
    </div>
  `;
}

/* ---------- 发送与流式接收 ---------- */
async function send(text, retry = false) {
  const content = String(text || '').trim();
  if (!content || state.busy) return;

  state.busy = true;
  els.send.disabled = true;
  els.newChat.disabled = true;
  els.input.value = '';
  if (retry) {
    state.messages.pop();
    renderMessages();
  } else {
    addMessage('user', content);
    state.messages.push({ role: 'user', content });
  }
  const question = state.messages.at(-2);
  if (confirmedBudget(question, content)) {
    state.profile = { ...state.profile, budget: content };
    renderProfile(state.profile);
  }
  persist();
  renderConversationList();

  const bubble = addMessage('assistant', '');
  bubble.textContent = '正在整理回复…';
  bubble.classList.add('typing');
  let raw = '';
  let planStream = false; // 当前流是否为方案生成流
  setChips([]);
  const GENERATING_HTML = '<span class="generating"><span class="spin"></span>正在生成采购清单，请稍等…</span>';

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ messages: state.messages.filter(m => !m.failed), profile: state.profile, plan: state.plan, session_id: state.sessionId }),
    });
    if (!res.ok) throw new Error('HTTP ' + res.status);

    const reader = res.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    let completed = false;
    while (!completed) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let idx;
      while ((idx = buffer.indexOf('\n\n')) >= 0) {
        const chunk = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        const line = chunk.split('\n').find((l) => l.startsWith('data:'));
        if (!line) continue;
        let obj;
        try { obj = JSON.parse(line.slice(5).trim()); } catch (e) { continue; }
        if (obj.error) throw new Error(obj.error);
        if (obj.profile) {
          state.profile = { ...state.profile, ...obj.profile };
          renderProfile(state.profile);
          persist();
        }
        if (obj.done) { completed = true; break; }
        if (obj.reset) {
          raw = '';
          planStream = false;
          bubble.textContent = '正在重新整理回复…';
          continue;
        }
        if (obj.delta) {
          raw += obj.delta;
          const visible = assistantText(raw, true);
          // 正文一旦出现方案引导语特征，立即切换为"生成中"，不再逐字显示引导语
          if (!planStream && /整理好|清单|详见下方|档采购/.test(visible)) {
            planStream = true;
          }
          if (planStream) {
            bubble.innerHTML = GENERATING_HTML;
          } else {
            bubble.innerHTML = inline(visible);
          }
          scrollBottom();
        }
      }
    }

    bubble.classList.remove('typing');

    // 解析隐藏元数据；给出方案时，卡片渲染完成后才显示正式引导语
    let displayText = assistantText(raw);
    if (!completed || !displayText || WAITING_FOR_SEARCH.test(displayText)) throw new Error(UNFINISHED_REPLY);
    let hasPlan = false;
    let quickReplies;
    let ask, stage;
    const m = raw.match(/<meta>([\s\S]*?)<\/meta>/);
    if (m) {
      try {
        const data = JSON.parse(m[1]);
        ask = data.ask;
        stage = data.stage;
        if (stage === 'quote') {
          state.plan = null;
          document.getElementById('planCard')?.remove();
        }
        if (Array.isArray(data.quick_replies)) {
          const choices = data.quick_replies.filter(s => typeof s === 'string' && s.trim() && s.length <= 48);
          if (choices.length || !data.quick_replies.length) quickReplies = [...new Set(choices.map(s => s.trim()))].slice(0, 8);
        }
        if (data.profile) {
          const updated = Object.entries(data.profile).filter(([, value]) => !isEmpty(value));
          state.profile = { ...state.profile, ...Object.fromEntries(updated) };
          renderProfile(state.profile);
        }
        if (data.plan) {
          hasPlan = true;
          displayText = '已为您整理好低 / 中 / 高三档采购清单，详见下方。';
          document.getElementById('planCard')?.remove();
          state.plan = data.plan;
          renderPlan(state.plan);
        }
      } catch (e) { /* 元数据解析失败不影响对话 */ }
    }
    // 只有真正生成了方案才显示引导语；被误判为方案流的普通回复恢复原文
    bubble.innerHTML = inline(displayText);
    state.messages.push({ role: 'assistant', content: displayText, ask, stage, quickReplies: hasPlan ? [] : quickReplies });
  } catch (err) {
    bubble.classList.remove('typing');
    const failure = err.message || UNFINISHED_REPLY;
    bubble.textContent = failure;
    state.messages.push({ role: 'assistant', content: failure, failed: true });
  } finally {
    state.busy = false;
    refreshChips();
    els.send.disabled = false;
    els.newChat.disabled = state.conversations.length >= MAX_CONVERSATIONS;
    els.input.focus();
    persist();
  }
}

/* ---------- 初始化 ---------- */
function init() {
  initDialogButtons();
  if (!restore()) createConversation();

  function setBadge(text, state) {
    const t = els.badge.querySelector('.mode-text');
    if (t) t.textContent = text; else els.badge.textContent = text;
    els.badge.className = 'mode-badge' + (state ? ' ' + state : '');
  }
  fetch('/api/config').then((r) => r.json()).then((cfg) => {
    if (cfg.configured) {
      setBadge('AI 已连接', 'live');
    } else {
      setBadge('演示模式', 'demo');
    }
  }).catch(() => {
    setBadge('模式检测失败', 'off');
  });

  els.send.addEventListener('click', () => send(els.input.value));
  els.input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send(els.input.value); }
  });
  els.quick.addEventListener('click', (e) => {
    const chip = e.target.closest('.chip');
    if (!chip) return;
    if (chip.hasAttribute('data-retry')) {
      const lastUser = state.messages[state.messages.length - 2];
      if (lastUser?.role === 'user' && state.messages.at(-1)?.failed) send(lastUser.content, true);
    } else send(chip.dataset.text);
  });
  els.profileList.addEventListener('click', (e) => {
    const row = e.target.closest('[data-edit]');
    if (!row || state.busy) return;
    const key = row.dataset.edit;
    const label = PROFILE_FIELDS.find(([k]) => k === key)?.[1] || '需求';
    const current = state.profile?.[key];
    const value = window.prompt(`更新${label}：输入新内容（留空表示暂未确定）`, Array.isArray(current) ? current.join('、') : (current || ''));
    if (value === null) return;
    const normalized = value.trim();
    const newValue = key === 'equipment_types' ? normalized.split(/[、,，]/).map(s => s.trim()).filter(Boolean) : normalized || '未知';
    state.profile = { ...(state.profile || {}), [key]: newValue };
    const correction = '更新' + label + '：' + (normalized || '暂未确定');
    state.messages.push({ role: 'user', content: correction, profileEdit: {key, value: normalized} });
    addMessage('user', correction);
    refreshChips();
    renderProfile(state.profile);
    persist();
  });
  els.gen.addEventListener('click', () => send('生成三档方案'));
  els.newChat.addEventListener('click', createConversation);
  els.convList.addEventListener('click', (e) => {
    const del = e.target.closest('.conv-del');
    if (del) { e.stopPropagation(); deleteConversation(del.dataset.del); return; }
    const item = e.target.closest('.conv-item');
    if (item) switchConversation(item.dataset.id);
  });
  els.reset.addEventListener('click', async () => {
    if (state.busy) return;
    const ok = await askConfirm('清空当前对话', '确定清空当前对话的所有消息和方案吗？此操作无法撤销。', '确认清空');
    if (!ok) return;
    state.messages = []; state.profile = null; state.plan = null; state.activeTier = 'mid';
    renderMessages();
    state.sessionId = 's' + Math.random().toString(36).slice(2);
    sessionStorage.setItem('procurementSession', state.sessionId);
    renderConversationList();
    persist();
  });
}

init();

