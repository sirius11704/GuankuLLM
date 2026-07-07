"""
管理台 · 企业微信智能机器人 WebSocket

消息 → HermesBridge.chat() (含上下文/对话历史/agent路由) → aibot_respond_msg 回复
"""
import json, logging, os, queue, re, threading, time
from datetime import datetime
import websocket
from sqlmodel import Session, select as sql_select
from app.database import engine
from app.models.system import SystemConfig
from app.models.user import User
from app.models.wecom import WeComBinding, WeComBindingCode

logger = logging.getLogger("wecom_ws")
WSS = "wss://openws.work.weixin.qq.com"
PING = 30; _stop = threading.Event(); _ws = None; _wsl = threading.Lock(); _thread = None
_task_queue = queue.Queue(); _ql = threading.Lock(); _qp = 0

class Task:
    def __init__(s, pos, rid, fu, ct, txt, b):
        s.pos=pos; s.rid=rid; s.fu=fu; s.ct=ct; s.txt=txt; s.b=b; s.created_at=time.time()

def start_websocket_client():
    global _thread
    _stop.clear()
    _thread=threading.Thread(target=_main, daemon=True, name="wecom-ws"); _thread.start()
    for i in range(3):  # 3 个并发 worker
        threading.Thread(target=_worker, daemon=True, name=f"wecom-w{i}").start()
    threading.Thread(target=_monitor, daemon=True, name="wecom-monitor").start()
    logger.info("WeCom-WS started (ws + 3 workers + monitor)")

def stop_websocket_client(): _stop.set()

def _cfg():
    try:
        with Session(engine) as s:
            ks=["wecom_enabled","wecom_bot_id","wecom_bot_secret"]
            rows=s.exec(sql_select(SystemConfig).where(SystemConfig.key.in_(ks))).all()
            d={r.key:r.value for r in rows}
            for k in ks: d.setdefault(k,"")
            return d
    except: return {"wecom_enabled":"false","wecom_bot_id":"","wecom_bot_secret":""}

def _ss(v):
    try:
        with Session(engine) as s:
            r=s.get(SystemConfig,"wecom_ws_connected")
            if r: r.value="true" if v else "false"
            else: s.add(SystemConfig(key="wecom_ws_connected",value="true" if v else "false"))
            s.commit()
    except: pass

def _main():
    global _ws; _ss(False); fail=0
    while not _stop.is_set():
        c=_cfg()
        if c["wecom_enabled"].lower() not in ("true","1","yes") or not c["wecom_bot_id"]: _ss(False); time.sleep(30); continue
        try:
            ws=websocket.create_connection(WSS,timeout=10)
            ws.send(json.dumps({"cmd":"aibot_subscribe","headers":{"req_id":f"gk_{int(time.time())}"},"body":{"bot_id":c["wecom_bot_id"],"secret":c["wecom_bot_secret"]}}))
            ws.settimeout(5); r=json.loads(ws.recv())
            if r.get("errcode")!=0: logger.error(f"WSS auth: {r.get('errmsg',r)}"); ws.close(); fail+=1; _ss(False); time.sleep(min(10*fail,300)); continue
            logger.info("WSS ✅"); fail=0; _ss(True)
            with _wsl: _ws=ws
            _loop(ws)
        except Exception as e: fail+=1; logger.warning(f"WSS: {e}"); _ss(False); time.sleep(min(10*fail,300))
    _ss(False)

def _loop(ws):
    pt=time.time()
    while not _stop.is_set():
        try:
            ws.settimeout(5); d=ws.recv()
            if not d: continue
            m=json.loads(d)
            if m.get("cmd")=="aibot_msg_callback": threading.Thread(target=_on_msg,args=(m,),daemon=True).start()
        except websocket.WebSocketTimeoutException:
            if time.time()-pt>PING:
                try: ws.send(json.dumps({"cmd":"ping"})); pt=time.time()
                except: break
        except Exception: break
    try: ws.close()
    except: pass

def _send(msg):
    global _ws
    with _wsl:
        if _ws:
            try: _ws.send(json.dumps(msg,ensure_ascii=False)); return True
            except Exception as e: logger.error(f"WS send: {e}")
    return False

def _reply(rid,content):
    return _send({"cmd":"aibot_respond_msg","headers":{"req_id":rid},"body":{"msgtype":"markdown","markdown":{"content":content}}})

def _on_msg(wrapped):
    body=wrapped.get("body",{}); rid=wrapped.get("headers",{}).get("req_id","")
    fu=body.get("from",{}).get("userid",""); ct=body.get("chattype","single")
    if body.get("msgtype")!="text": return
    txt=body.get("text",{}).get("content","").strip()
    if not txt: return
    logger.info(f"msg {fu}: {txt[:120]}")

    with Session(engine) as s:
        b=s.exec(sql_select(WeComBinding).where(WeComBinding.wecom_user_id==fu,WeComBinding.is_active==True)).first()
        u=s.get(User,b.system_user_id) if b else None
        uname=u.username if u else "?"
        _log(s,body.get("msgid",""),fu,b.system_user_id if b else None,uname,"incoming",txt[:200])

        m=re.match(r"^绑定(码|\s*)?(\d{6})\s*$|^(\d{6})$",txt)
        if m:
            code=m.group(2) or m.group(3)
            bc=s.exec(sql_select(WeComBindingCode).where(WeComBindingCode.code==code,WeComBindingCode.used==False,WeComBindingCode.expires_at>datetime.now())).first()
            if bc:
                ex=s.exec(sql_select(WeComBinding).where(WeComBinding.system_user_id==bc.system_user_id)).first()
                corp_cfg = s.get(SystemConfig, "wecom_corp_id")
                curr_corp = corp_cfg.value if corp_cfg else ""
                if ex: ex.wecom_user_id=fu; ex.is_active=True; ex.bound_at=datetime.now(); ex.wecom_corp_id=curr_corp; s.add(ex)
                else: s.add(WeComBinding(wecom_user_id=fu,system_user_id=bc.system_user_id,wecom_corp_id=curr_corp))
                bc.used=True; bc.wecom_user_id=fu; bc.used_at=datetime.now(); s.add(bc); s.commit()
                _reply(rid,"## ✅ 绑定成功！\n\n你现在可以通过企业微信与管理系统交互。")
                return
            else: _reply(rid,"❌ 绑定码无效或已过期。"); return

        if not b: _reply(rid,"## 👋 你好！\n\n请先登录 **guankullm.top** → 点击右上角头像 → **企业微信绑定** → 生成绑定码 → **将6位数字直接发送给我** 即可完成绑定。"); return
        from datetime import date as _date; _today=_date.today(); _lr=b.last_reset_date.date() if b.last_reset_date else None
        if _lr != _today: b.messages_today=0; b.last_reset_date=datetime.now()
        if (b.messages_today or 0) >= (b.daily_limit or 50): _reply(rid,"⚠️ 今日次数已达上限。"); return

        b.last_active=datetime.now(); b.messages_today=(b.messages_today or 0)+1; s.add(b); s.commit()

        global _qp
        with _ql: _qp+=1; pos=_qp
        akey = b.agent_key or "general_consulting"
        t=Task(pos=pos,rid=rid,fu=fu,ct=ct,txt=txt,b=b); t.akey=akey
        _task_queue.put(t)
        _reply(rid,f"## 📨 已接收，正在处理，请耐心等待...\n\n排队号: **{pos}** | 前方: **{_task_queue.qsize()-1}** | Agent: {akey}")


def _worker():
    """HermesBridge 处理 (上下文+记忆+历史+agent路由)

    使用扩展调用模式：首次 90s 超时后不杀进程，通知用户后继续等待。
    """
    EXTENDED_TIMEOUT = int(os.environ.get("HERMES_EXTENDED_TIMEOUT", "180"))

    while not _stop.is_set():
        try: t=_task_queue.get(timeout=2)
        except queue.Empty: continue
        logger.info(f"处理 [{t.pos}] {t.fu}: {t.txt[:60]}")
        try:
            with Session(engine) as s:
                u=s.get(User,t.b.system_user_id) if t.b else None
                if not u: _reply(t.rid,"❌ 用户不存在"); _task_queue.task_done(); continue
                from app.services.hermes_bridge import chat_extended
                from app.services.hermes_client import HermesClient
                akey=getattr(t,'akey',t.b.agent_key if t.b else 'general_consulting') or 'general_consulting'

                reply, is_pending, proc = chat_extended(s,u,t.txt,agent_key=akey,channel="wecom",binding=t.b)

                if is_pending and proc is not None:
                    # 首次超时，通知用户后继续等待
                    est_min = max(1, EXTENDED_TIMEOUT // 60)
                    _reply(t.rid,
                        f"⏱ **单次思考超时**\n\n"
                        f"系统仍在构建回复，预计 **{est_min}** 分钟内完成，"
                        f"完成后自动向你提供回复。"
                    )
                    logger.info(f"[{t.pos}] 首次超时，继续等待最多 {EXTENDED_TIMEOUT}s")
                    final = HermesClient.wait_extended(proc, timeout=EXTENDED_TIMEOUT)

                    if final.ok and final.stdout.strip():
                        reply = final.stdout.strip()
                        logger.info(f"[{t.pos}] 扩展等待完成 | output_len={len(reply)}")
                    elif final.error_type == "timeout_extended":
                        _reply(t.rid,
                            "⚠️ **处理超时**\n\n"
                            "回复构建时间过长，请尝试简化问题后重试。"
                        )
                        _task_queue.task_done()
                        continue
                    else:
                        _reply(t.rid,
                            f"⚠️ 处理异常（{final.error_type or '未知错误'}），请稍后重试。"
                        )
                        _task_queue.task_done()
                        continue

                # 截断过长回复
                if len(reply) > 4000:
                    reply = reply[:3980] + "\n…(已截断)"
                _reply(t.rid,reply)
        except Exception as e:
            logger.error(f"[{t.pos}] error: {e}"); _reply(t.rid,f"❌ 处理异常: {e}")
        _task_queue.task_done()


def _monitor():
    while not _stop.is_set():
        time.sleep(120)
        try:
            import psutil
            for p in psutil.process_iter(['pid','create_time','name']):
                if p.info['name'] and 'hermes' in p.info['name'].lower():
                    if time.time()-p.info['create_time']>600:
                        logger.warning(f"kill stale hermes pid={p.info['pid']}"); p.kill()
        except: pass


def _log(s,mid,wid,uid,uname,dir,preview):
    try:
        from app.models.wecom import WeComMessageLog
        s.add(WeComMessageLog(msgid=mid,wecom_user_id=wid,system_user_id=uid,username=uname,direction=dir,content_preview=preview[:100],chat_type="single")); s.commit()
    except: pass
