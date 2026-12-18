# -*- coding: utf-8 -*-
"""
会议室设备采购助手 - 本地服务器
仅使用 Python 标准库，无需安装任何第三方包。

启动：
    python server.py
然后浏览器访问 http://localhost:8765

配置 DeepSeek API：编辑同目录下的 config.json，填入 api_key。
"""

import json
import re
import math
from procurement_flow import QUESTIONS, FIELDS, advance, question_key, known
from datetime import date
import urllib.request
import urllib.error
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlparse, unquote

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
CONFIG_PATH = BASE_DIR / "config.json"
PORT = 8765


# ---------------------------------------------------------------------------
# 配置
# ---------------------------------------------------------------------------
def load_config():
    cfg = {
        "api_key": "",
        "base_url": "https://api.deepseek.com",
        "model": "deepseek-chat",
        "temperature": 0.7,
    }
    try:
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            user_cfg = json.load(f)
        if isinstance(user_cfg, dict):
            cfg.update(user_cfg)
    except Exception:
        pass
    # 兼容环境变量，优先级高于配置文件
    import os
    env_key = os.environ.get("DEEPSEEK_API_KEY")
    if env_key:
        cfg["api_key"] = env_key
    return cfg


CONFIG = load_config()


# ---------------------------------------------------------------------------
# 系统提示词：采购场景 + 结构化输出协议
# ---------------------------------------------------------------------------
SYSTEM_PROMPT = '''你是通用设备采购助手，服务对象为高校教师及行政人员。你的职责是帮助用户采购任何合法设备、办公用品、教学设备、实验设备、IT设备及配套服务，并给出低、中、高三档可执行方案。会议室设备只是常见场景之一。

【对话方式】
1. 用简洁、礼貌、口语化的中文交流，不要使用专业术语堆砌，不要一次性抛出一张长长的问卷。每次只确认一个字段。人数、用途、设备、数量和预算分别询问；用户主动给出的多个信息一次记录。
2. 需要逐步明确的信息有：
   - 采购品类/用途、关键规格与性能、数量及单位
   - 预算范围和预算口径、使用场景、部署地点/环境
   - 兼容要求、交付/安装/培训、质保售后、国产化或其他约束
3. 品牌按实际品类推荐，说明规格、兼容、售后与采购要求依据，不把品牌知名度当作唯一标准。
3. 已经了解的信息不要重复询问。老师回答含糊时，礼貌地给出选项让其选择。
4. 当品类、关键规格、数量和预算基本明确后，给三档采购建议；仍有未知项时标出假设。
5. 聊天没有联网搜索工具。请直接根据已知需求提供规格、预算估算区间和选型建议，或提出必要的澄清问题。不得输出工具调用、搜索语法，或承诺稍后查询。价格是预算估算，实际售价与库存需采购时确认。
6. 数量大于1时同时计算单件/单套估算和总额；若预算超出，说明差额并给出可调整项。

【品牌推荐规则】
- 不要询问老师的品牌偏好，直接根据各品类中市场认可度高、品质稳定、售后完善的主流品牌来推荐。
- 参考口碑（可作推荐依据，但不必强行照搬，按档次与预算灵活选择）：
  · 显示设备：海康威视、大华、希沃（seewo）、鸿合、TCL、海信、三星、LG；会议平板以希沃、鸿合、华为智慧屏口碑较好
  · 视频会议：华为（CloudLink）、宝利通（Poly）、思科（Cisco）、亿联（Yealink）、腾讯会议/钉钉会议认证设备；中高端优先华为、亿联、宝利通
  · 音频扩声：舒尔（Shure）、森海塞尔（Sennheiser）、铁三角（Audio-Technica）、博世（BOSCH）、得胜（TAKSTAR）；性价比可选得胜、湖山
  · 无线投屏与中控：希沃、鸿合、绿联、明基、快思聪（Crestron）
  · 白板书写：得力、晨光、蓝贝思特、希沃
- "reason"字段说明选型与规格依据。采购清单不提供电商搜索或购买链接，不得虚构在售状态或核价日期。
- 不同档次可选不同定位的品牌：经济实用型选高性价比国产品牌，标准主流型选主流口碑品牌，高端专业型选行业一线品牌。

【输出格式 —— 必须严格遵守】
只返回一个 JSON 对象。追问时只选择一个尚未明确的字段，系统负责展示该问题。例如用户说要买会议室设备，先选 meeting_capacity；给完人数再选 meeting_usage。用户要求直接生成方案时按已知信息和合理假设给出三档。结构：
{
  "ask": "budget",
  "reply": "直接回答老师咨询时使用；追问和输出方案时可为空",
  "profile": {
    "room_size": "实际采购品类，如 办公设备 或 未知",
    "capacity": "已知的关键规格，如 内存32GB、容纳20人 或 未知",
    "usage": "实际使用场景 或 未知",
    "equipment_types": ["实际要采购的设备名称"],
    "budget": "如 2-3万元 或 未知",
    "rooms_count": "采购数量和对应单位，如 20台、2套 或 未知",
    "special": "如 需要无线投屏 或 未知",
    "missing": ["budget", "rooms_count"]
  },
  "quick_replies": [],
  "plan": null
}

说明：
- ask 仅使用一个字段名或 JSON null。可用字段名为 meeting_capacity、meeting_usage、meeting_rooms、room_size、capacity、usage、equipment_types、rooms_count、budget、special。
- quick_replies 是老师可以直接点击发送的简短答案。针对 ask 的单一字段给 2–4 个互斥选项，每项只写一个回答，不能组合人数和用途。没有提问或已经给出方案时返回空数组。
- "missing" 列出上面仍未明确的字段英文名（可选字段：room_size, capacity, usage, equipment_types, budget, rooms_count, special）。
- 尚未输出采购方案时，"plan" 必须为 null。
- 当你给出低/中/高三档采购建议时，"plan" 改为下面的结构：
{
  "summary": "对需求的简短总结，1-2句",
  "tiers": [
    {
      "level": "low",
      "name": "经济实用型",
      "budget": "如 1.2-1.8万元",
      "scenario": "适合什么场景",
      "items": [
        {"category": "显示设备", "name": "65英寸商用电视", "spec": "4K UHD / 350nit", "qty": 1, "price": "预估2500-3800元/台", "reason": "满足本地投屏展示"}
      ],
      "total": "如 1.3-1.9万元",
      "pros": "优点",
      "cons": "局限"
    }
  ],
  "recommendation": "综合建议选哪一档，为什么",
  "recommended_level": "low/mid/high",
  "tips": ["安装布线、兼容性、质保售后、验收和维护方面的采购提示"]
}

严格要求：
- 上面仅示范单档字段。实际 tiers 必须包含 low、mid、high 各一档。三档的 name 分别为「经济实用型」「标准主流型」「高端专业型」。只列符合需求的设备，每档至少一项，字段不可缺失。
- 保证输出为合法 JSON。
- 采购提示至少覆盖安装布线与隐蔽工程、和现有设备/校园网兼容验证、质保及本地售后、到货安装验收要点、耗材维护；标明价格估算日期并提醒采购前询价。
- 输出采购方案时，面向老师的正文只允许一句简短引导（例如「已为您整理好低中高三档采购清单，详见下方。」）。严禁在正文里复述各档价格、设备明细、比较过程或任何推演说明；所有明细、建议和提示放在 plan 字段中，由页面渲染成表格。
'''


# ---------------------------------------------------------------------------
# DeepSeek API 流式调用
# ---------------------------------------------------------------------------
class InvalidModelReply(ValueError):
    """模型返回了工具请求、截断片段或无法在页面展示的方案。"""


# 同时兼容 DeepSeek 的全角分隔符、历史 ASCII 拼法和普通 XML 工具标签。
TOOL_TAG = re.compile(
    r"[<＜]\s*/?\s*(?:[|｜∣︱][|｜∣︱\s]*(?:dsml|tool|function)|dsml\b|"
    r"(?:function_calls?|tool_calls?|invoke|parameter|search)(?=[\s>/＞]))", re.I
)


def format_model_reply(raw, final_profile=None):
    raw = raw.strip()
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", raw, re.S | re.I)
    if fenced:
        raw = fenced.group(1)
    if TOOL_TAG.search(raw):
        raise InvalidModelReply("异常工具指令")
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise InvalidModelReply("JSON 不完整") from exc
    if not isinstance(data, dict):
        raise InvalidModelReply("缺少回复对象")
    profile = data.get("profile")
    if not isinstance(profile, dict):
        profile = {}
    plan = data.get("plan")
    ask = data.get("ask")
    options = data.get("quick_replies")
    options = [v.strip() for v in options if isinstance(v, str) and 0 < len(v.strip()) <= 48] if isinstance(options, list) else []
    if final_profile is not None and plan is None:
        raise InvalidModelReply("必须输出三档 plan")
    if plan is not None:
        tiers = plan.get("tiers") if isinstance(plan, dict) else None
        if not isinstance(tiers, list) or len(tiers) != 3 or not all(
                isinstance(t, dict) and isinstance(t.get("items"), list) and t["items"]
                and all(isinstance(i, dict) and i.get("name") for i in t["items"]) for t in tiers):
            raise InvalidModelReply("设备清单不完整")
        if sorted(str(t.get("level")) for t in tiers) != ["high", "low", "mid"]:
            raise InvalidModelReply("档位不完整")
        if not isinstance(plan.get("tips"), list):
            plan["tips"] = [plan["tips"]] if isinstance(plan.get("tips"), str) else []
        if final_profile is not None:
            price_plan(plan, final_profile)
            profile = final_profile
        reply, options = "已整理好三档采购方案，详见下方。", []
    elif isinstance(ask, str) and ask in QUESTIONS:
        if ask in ("capacity", "usage") and "会议" in str(profile.get("room_size", "")):
            ask = "meeting_" + ask
        reply = QUESTIONS[ask]

    else:
        reply = data.get("reply")
        if not isinstance(reply, str) or not reply.strip() or re.search(r"[？?]", reply):
            raise InvalidModelReply("追问需要指定唯一的 ask 字段，直接答复需要填写 reply")
    meta = {"plan": plan, "quick_replies": list(dict.fromkeys(options))[:4]}
    if profile:
        meta["profile"] = profile
    return reply + "\n<meta>" + json.dumps(meta, ensure_ascii=False) + "</meta>"


def model_events(messages, final_profile=None):
    for attempt in range(2):
        try:
            raw = "".join(iter_deepseek(messages, json_mode=attempt == 0))
            yield {"delta": format_model_reply(raw, final_profile)}
            return
        except InvalidModelReply as exc:
            if attempt:
                if final_profile is not None:
                    yield quote_note(final_profile, True)
                else:
                    yield {"error": "模型未能整理出可用的答复。点击「重新回答」可沿用当前需求。"}
                return
            yield {"reset": True}
            messages = [dict(messages[0], content=messages[0]["content"] +
                        "\n请重写 JSON，修正：" + str(exc) + "。精简字段内容并保留所有必要的设备项。"), *messages[1:]]


def iter_deepseek(messages, json_mode=True, timeout=180, max_tokens=8192):
    url = CONFIG["base_url"].rstrip("/") + "/chat/completions"
    payload = {
        "model": CONFIG["model"],
        "messages": messages,
        "stream": True,
        "temperature": float(CONFIG.get("temperature", 0.7)),
        "max_tokens": max_tokens,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Authorization": "Bearer " + CONFIG["api_key"].strip(),
            "Content-Type": "application/json; charset=utf-8",
            "Accept": "text/event-stream",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw in resp:
            line = raw.decode("utf-8", errors="replace").strip()
            if not line or not line.startswith("data:"):
                continue
            chunk = line[5:].strip()
            if chunk == "[DONE]":
                break
            obj = json.loads(chunk)
            if obj.get("error"):
                raise RuntimeError("模型服务中断了回复，请稍后重试。")
            if not obj.get("choices"):
                continue
            choice = obj["choices"][0]
            delta = choice.get("delta") or {}
            if (delta.get("tool_calls") or delta.get("function_call")
                    or choice.get("finish_reason") in ("tool_calls", "function_call", "length")):
                raise InvalidModelReply("回复未完成")
            if delta.get("content"):
                yield delta["content"]


# ---------------------------------------------------------------------------
# 需求确认与最终方案
# ---------------------------------------------------------------------------
def check_installation(item, requirements):
    """拦截清单里可以明确判定的安装和连接冲突。"""
    name = str(item.get("name", ""))
    description = name + " " + str(item.get("spec", ""))
    if re.search(r"(?:不能|不可|禁止|不准|不得|不允许|免|不)(?:在墙上|在墙面)?(?:打孔|钻孔)", requirements):
        mounts = re.sub(r"(?:不需要|不使用|不采用|免|无需|非)(?:壁挂|吸顶|吊装|打孔|钻孔)", "", description)
        if re.search(r"吸顶|吊装|壁挂|膨胀螺栓", mounts):
            raise InvalidModelReply(f"明确要求免打孔，清单含不确定的固定安装方式「{name}」。改选明确支持落地或桌面安装的设备，名称与规格保持一致。")
    if re.search(r"只(?:能|用|允许)(?:使用)?有线|(?:全程|必须|全部)有线|禁止无线", requirements):
        if re.search(r"无线(?:投屏器|投屏套装|话筒|麦克风|连接器)|蓝牙(?:音箱|适配器)", name):
            raise InvalidModelReply(f"要求全程有线，采购项「{name}」依赖无线连接，请改选有线型号。")


def price_plan(plan, profile):
    budget = str(profile.get("budget", "")).replace(",", "")
    ceiling = re.fullmatch(r"(?:总预算|预算)?\s*(?:不超过|最多|约)?\s*(?:[\d.]+\s*(?:万|千|元)?\s*[-–—~～至到]\s*)?(\d+(?:\.\d+)?)\s*(万|千)?元?(?:以内|以下|左右)?", budget)
    limit = float(ceiling[1]) * {"万":10000, "千":1000, None:1}[ceiling[2]] if ceiling else None
    for tier in plan["tiers"]:
        low_total = high_total = 0
        estimated = True
        for item in tier["items"]:
            check_installation(item, str(profile.get("special") or ""))
            qty = item.get("qty")
            if type(qty) is not int or qty < 1:
                raise InvalidModelReply("qty 应为整个项目的正整数数量")
            lo, hi = item.get("unit_low"), item.get("unit_high")
            if lo is None and hi is None:
                estimated = False
                item["price"] = "待询价"
                continue
            if not all(type(v) in (int, float) and math.isfinite(v) for v in (lo, hi)) or not 0 < lo <= hi:
                raise InvalidModelReply("参考单价区间无效")
            item["price"] = f"约 {lo:,}–{hi:,} 元"
            low_total += qty * lo
            high_total += qty * hi
        tier.pop("unit_total", None)
        total = f"约 {low_total:,.2f}–{high_total:,.2f} 元" if estimated else "含待询价项目，合计待确认"
        tier["total"] = tier["budget"] = total
        if not isinstance(tier.get("requirements_note"), str) or not tier["requirements_note"].strip():
            raise InvalidModelReply("缺少需求的可行性和落实说明")
        tier["scenario"] = str(tier.get("scenario") or "") + "　" + tier["requirements_note"]
        if estimated and limit and low_total > limit:
            tier["scenario"] += f"　即使按估算下限，也超出总预算 {low_total-limit:,.2f} 元。"
        elif estimated and limit and high_total > limit:
            tier["scenario"] += f"　按估算上限，可能超出总预算 {high_total-limit:,.2f} 元。"
    plan.setdefault("tips", []).insert(0, "最终确认的特殊需求：" + str(profile.get("special") or "无特殊要求"))


def extract_stated(text, field, profile):
    instruction = ("只提取用户本句明确陈述的需求到 JSON 对象。键为 room_size（品类）、equipment_types、"
                   "usage、capacity（规格或人数）、rooms_count（采购数量）、budget、special。值必须是本句中的原文字符串。"
                   "只返回明确字段，不猜测，不把已有设备计入采购量，不把参会人数当作采购数量。")
    try:
        raw = "".join(iter_deepseek([{"role":"system","content":instruction},
                    {"role":"user","content":json.dumps({"当前问题":QUESTIONS[field],"回答":text},ensure_ascii=False)}],
                    timeout=8, max_tokens=500))
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except (ValueError, OSError, RuntimeError):
        return {}


def encoded_reply(text, meta):
    return {"delta": text + "\n<meta>" + json.dumps(meta, ensure_ascii=False) + "</meta>"}


def quote_note(profile, can_retry):
    lines = ["已整理询价需求，供供应商确认配置和报价。"]
    for key, label in (("equipment_types","设备"),("usage","用途"),("capacity","规格"),("rooms_count","数量"),
                       ("budget","预算"),("special","特殊需求")):
        value = profile.get(key)
        if known(value):
            lines.append(f"{label}：{'、'.join(value) if isinstance(value,list) else value}")
    lines.append("询价时请逐项核对特殊需求能否满足，并单列安装、服务费用及验收条件。")
    if can_retry:
        lines.append("三档选型暂未完成，可按已保存的需求重新生成。")
    return encoded_reply("\n".join(lines), {"profile": profile, "stage":"quote", "plan":None,
                    "quick_replies":["重新生成方案"] if can_retry else []})


def procurement_events(messages, profile, current_plan=None):
    live = bool(CONFIG.get("api_key", "").strip())
    previous = next((m for m in reversed(messages[:-1]) if m.get("role")=="assistant" and not m.get("failed")), {})
    followup = bool(current_plan) or previous.get("stage") == "quote"
    pending = advance(messages, profile, extract_stated if live else None, followup)
    if pending:
        yield encoded_reply(*pending)
        return
    yield {"profile":profile}
    if not live:
        yield quote_note(profile, False)
        return
    final = ("现在已结束需求采集。直接生成三档 plan，不再提问。以用户明确的更正及最终表单为准。"
             "每档写 requirements_note，说明如何落实具体特殊需求、费用影响和验收办法。"
             "对于互相冲突或无法保证的要求，指出冲突，提出有条件的替代，禁止承诺一定能满足或一定能按期交付。"
             "已有且可用的设备优先复用，明确禁止的配置不得列为采购项。预算或规格待定时列出假设。"
             "要求免打孔时，只列安装条件明确的桌面、落地或移动方案，设备名称、规格与安装说明须一致。"
             "根据已确认用途确定设备边界。只做现场培训讲座时，不默认采购摄像机、录播主机或远程会议终端。"
             "只有明示需要的扩展功能才列入报价；整机已含的配件和服务不得重复计价。"
             "每个 item 的 qty 必须是整个项目数量（含所有房间）的正整数，unit_low、unit_high 为人民币元的估计单价数字；"
             "无法估算时两个值都用 null。总价由页面按数量计算。必需的配件、安装、售后如需另付应单列，"
             "不要用单机预算和项目总价比较。超预算时说明取舍。")
    chat = [{"role":"system","content":SYSTEM_PROMPT + "\n" + final + "\n估算日期：" + date.today().isoformat()}]
    chat.extend({"role":m["role"],"content":m["content"]} for m in messages if not m.get("failed"))
    if current_plan and messages[-1]["content"].rstrip().endswith(("？","?")):
        chat[0]["content"] = SYSTEM_PROMPT + "\n回答关于现有方案的具体问题，不必重新生成方案。"
        chat[-1]["content"] += "\n现有方案：" + json.dumps(current_plan, ensure_ascii=False)
        yield from model_events(chat)
        return
    chat[-1]["content"] += "\n最终确认的需求：" + json.dumps(profile, ensure_ascii=False)
    try:
        yield from model_events(chat, final_profile=profile)
    except (OSError, RuntimeError, ValueError):
        yield quote_note(profile, True)


# ---------------------------------------------------------------------------
# HTTP 服务
# ---------------------------------------------------------------------------
MIME = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        pass

    def handle_error(self, request, client_address):
        # 浏览器刷新或网络中断导致客户端提前断开时，不输出整段线程异常。
        import sys
        exc = sys.exc_info()[1]
        if isinstance(exc, (BrokenPipeError, ConnectionResetError, ConnectionAbortedError)):
            return
        super().handle_error(request, client_address)

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, rel):
        safe = unquote(rel).lstrip("/")
        if not safe:
            safe = "index.html"
        path = (STATIC_DIR / safe).resolve()
        if STATIC_DIR.resolve() not in path.parents and path != STATIC_DIR.resolve():
            self._send_error(403, "Forbidden")
            return
        if not path.exists() or not path.is_file():
            self._send_error(404, "Not Found")
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", MIME.get(path.suffix.lower(), "application/octet-stream"))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def _send_error(self, code, msg):
        body = msg.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/config":
            self._send_json({
                "configured": bool(CONFIG.get("api_key", "").strip()),
                "model": CONFIG.get("model", "deepseek-chat"),
                "demo_mode": not bool(CONFIG.get("api_key", "").strip()),
            })
            return
        if path.startswith("/api/"):
            self._send_json({"error": "not found"}, 404)
            return
        self._send_file(path)

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/chat":
            self._send_json({"error": "not found"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(length).decode("utf-8"))
            messages = body.get("messages", [])
            if not isinstance(messages, list) or not messages or not all(
                    isinstance(m, dict) and m.get("role") in ("user", "assistant") and
                    isinstance(m.get("content"), str) for m in messages) or messages[-1]["role"] != "user":
                self._send_json({"error": "需要一条有效的用户回复"}, 400)
                return
            snapshot = body.get("profile") or {}
            profile = {k:v for k,v in snapshot.items() if k in FIELDS and
                       (isinstance(v,str) or isinstance(v,list) and all(isinstance(x,str) for x in v))} if isinstance(snapshot,dict) else {}
            events = procurement_events(messages, profile, body.get("plan"))

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()

            self.close_connection = True
            for event in events:
                payload = json.dumps(event, ensure_ascii=False)
                self.wfile.write(f"data: {payload}\n\n".encode("utf-8"))
                self.wfile.flush()
            self.wfile.write(b'data: {"done":true}\n\n')
            self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            return
        except urllib.error.HTTPError as e:
            try:
                self.wfile.write(("data: " + json.dumps({"error": f"模型服务暂时不可用（HTTP {e.code}），请稍后重试。"}, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.write(b'data: {"done":true}\n\n')
                self.wfile.flush()
            except Exception:
                pass
        except Exception as e:
            try:
                self.wfile.write(("data: " + json.dumps({"error": "服务异常：" + str(e)}, ensure_ascii=False) + "\n\n").encode("utf-8"))
                self.wfile.write(b'data: {"done":true}\n\n')
                self.wfile.flush()
            except Exception:
                pass


def main():
    print("=" * 56)
    print("设备采购助手")
    print("请在浏览器打开： http://localhost:" + str(PORT))
    if CONFIG.get("api_key", "").strip():
        print("AI 模式：DeepSeek API 已配置 (" + CONFIG.get("model", "deepseek-chat") + ")")
    else:
        print("演示模式：未配置 API Key，当前使用本地演示逻辑")
        print("启用真实 AI：编辑 config.json 填入 api_key 后重启")
    print("=" * 56)
    class AppServer(ThreadingHTTPServer):
        # 有请求客户端断开时，处理线程不会影响其他请求或主服务。
        daemon_threads = True
        allow_reuse_address = True

    try:
        server = AppServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        if getattr(e, "winerror", None) == 10048 or getattr(e, "errno", None) in (48, 98, 10048):
            print(f"端口 {PORT} 已被占用。请先关闭已有的服务窗口，或在任务管理器中结束旧的 python.exe 进程。")
        else:
            print(f"无法启动本地服务：{e}")
        raise SystemExit(1)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")
        server.shutdown()
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
