"""Jornada E2E offline com navegador real (spec 0010, T06 / CA-09).

Executar DENTRO do netns do laboratório, com a stack ativa:
    scripts/offline/guildbox-offline.sh run python ../scripts/offline/e2e_journey.py --out DIR

Usa Chrome/Chromium headless via CDP (websockets da venv, sem dependência nova).
Dados 100 % sintéticos. O canal é SIMULADO: o webhook inbound é assinado com um
segredo HMAC sintético local e a entrega fica em CHANNEL_DELIVERY_MODE=simulated.
Toda requisição feita pelo navegador é registrada e precisa ser loopback.
"""

import argparse
import base64
import hashlib
import hmac
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from websockets.sync.client import connect

WEB = "http://localhost:5173"
API = "http://localhost:8000/api/v1"
RUN = time.strftime("%H%M%S")
EMAIL = f"dono.c3.{RUN}@example.com"
PASSWORD = "senha-sintetica-c3"
COMPANY = f"Barbearia Exemplo C3 {RUN}"
CDP_PORT = 9222
LOOPBACK = {"localhost", "127.0.0.1", "[::1]", "::1"}


class Browser:
    def __init__(self, out: Path, binary: str) -> None:
        self.out = out
        profile = out / "chrome-profile"
        shutil.rmtree(profile, ignore_errors=True)
        self.proc = subprocess.Popen(
            [
                binary, "--headless=new", f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={profile}", "--no-first-run", "--no-default-browser-check",
                "--disable-background-networking", "--disable-sync", "--disable-component-update",
                "--disable-features=Translate,OptimizationHints,MediaRouter,AutofillServerCommunication",
                "--window-size=1366,900", "--no-sandbox", "about:blank",
            ],
            stdout=(out / "chrome.log").open("w"), stderr=subprocess.STDOUT,
        )
        target = None
        for _ in range(100):
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list") as response:
                    pages = [t for t in json.load(response) if t["type"] == "page"]
                if pages:
                    target = pages[0]
                    break
            except OSError:
                pass
            time.sleep(0.2)
        if target is None:
            raise RuntimeError("Chrome não abriu a porta CDP")
        self.ws = connect(target["webSocketDebuggerUrl"], max_size=50_000_000, legacy=True)
        self.next_id = 0
        self.requests: list[str] = []
        self.responses: dict[str, dict] = {}
        self.send("Network.enable")
        self.send("Page.enable")
        self.send("Runtime.enable")

    def _drain(self, message: dict) -> None:
        method = message.get("method")
        if method == "Network.requestWillBeSent":
            self.requests.append(message["params"]["request"]["url"])

    def send(self, method: str, params: dict | None = None, timeout: float = 60) -> dict:
        self.next_id += 1
        wanted = self.next_id
        self.ws.send(json.dumps({"id": wanted, "method": method, "params": params or {}}))
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            message = json.loads(self.ws.recv(timeout=max(0.1, deadline - time.monotonic())))
            if message.get("id") == wanted:
                if "error" in message:
                    raise RuntimeError(f"CDP {method}: {message['error']}")
                return message.get("result", {})
            self._drain(message)
        raise TimeoutError(method)

    def js(self, expression: str, timeout: float = 60):
        result = self.send(
            "Runtime.evaluate",
            {"expression": expression, "awaitPromise": True, "returnByValue": True},
            timeout=timeout,
        )
        if "exceptionDetails" in result:
            raise RuntimeError(f"JS falhou: {result['exceptionDetails']}")
        return result["result"].get("value")

    def goto(self, url: str) -> None:
        self.send("Page.navigate", {"url": url})
        self.wait("document.readyState === 'complete'", 30)

    def wait(self, condition: str, timeout: float) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.js(f"Boolean({condition})"):
                return
            time.sleep(0.3)
        raise TimeoutError(condition)

    def fill(self, label: str, value: str) -> None:
        """Preenche o controle ligado a <label> (React controlado: setter nativo + input)."""
        ok = self.js(
            f"""(() => {{
              const label = [...document.querySelectorAll('label')]
                .find(l => l.textContent.trim().startsWith({json.dumps(label)}));
              if (!label) return false;
              const el = label.htmlFor ? document.getElementById(label.htmlFor)
                : label.querySelector('input,textarea');
              if (!el) return false;
              const proto = el.tagName === 'TEXTAREA' ? HTMLTextAreaElement : HTMLInputElement;
              const setter = Object.getOwnPropertyDescriptor(proto.prototype, 'value').set;
              setter.call(el, {json.dumps(value)});
              el.dispatchEvent(new Event('input', {{bubbles: true}}));
              return true;
            }})()"""
        )
        if not ok:
            raise RuntimeError(f"campo {label!r} não encontrado")

    def click_button(self, text: str) -> None:
        ok = self.js(
            f"""(() => {{
              const b = [...document.querySelectorAll('button')]
                .find(b => b.textContent.trim().includes({json.dumps(text)}) && !b.disabled);
              if (!b) return false; b.click(); return true;
            }})()"""
        )
        if not ok:
            raise RuntimeError(f"botão {text!r} não encontrado/habilitado")

    def screenshot(self, name: str) -> None:
        data = self.send("Page.captureScreenshot", {"format": "png"})["data"]
        (self.out / f"{name}.png").write_bytes(base64.b64decode(data))

    def close(self) -> None:
        try:
            self.ws.close()
        finally:
            self.proc.terminate()
            self.proc.wait(10)


def api(method: str, path: str, token: str | None = None, body=None, raw: bytes | None = None,
        headers: dict | None = None, base: str = API):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    request = urllib.request.Request(f"{base}{path}", data=data, method=method)
    if body is not None:
        request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    for key, value in (headers or {}).items():
        request.add_header(key, value)
    try:
        with urllib.request.urlopen(request, timeout=600) as response:
            text = response.read().decode()
            return response.status, (json.loads(text) if text else None)
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def wait_until(check, timeout: float, what: str):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = check()
        if value:
            return value
        time.sleep(1)
    raise TimeoutError(what)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--skip-playground", action="store_true")
    parser.add_argument("--chrome", default=shutil.which("google-chrome") or "chromium")
    args = parser.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {"steps": []}

    def step(name: str, **data) -> None:
        entry = {"step": name, "t": time.strftime("%H:%M:%S"), **data}
        report["steps"].append(entry)
        print(json.dumps(entry, ensure_ascii=False)[:600], flush=True)

    browser = Browser(out, args.chrome)
    try:
        # 1. Cadastro e login pela UI real.
        browser.goto(f"{WEB}/cadastro")
        browser.fill("Nome da empresa", COMPANY)
        browser.fill("Seu nome", "Operador Sintético")
        browser.fill("E-mail", EMAIL)
        browser.fill("Senha", PASSWORD)
        browser.screenshot("01-cadastro")
        browser.js("document.querySelector('form').requestSubmit()")
        browser.wait("location.pathname.startsWith('/app')", 30)
        token = browser.js("sessionStorage.getItem('guildbox.access_token')")
        assert token, "token não gravado"
        browser.wait("document.body.innerText.length > 50", 20)
        browser.screenshot("02-dashboard")
        step("signup_ui", path=browser.js("location.pathname"))

        # 2. Canal (Instagram, ainda não conectado) e Funcionário Virtual pela API.
        status, channel = api("POST", "/channels", token,
                              {"type": "instagram", "name": "Instagram demo"})
        assert status == 201, channel
        status, agent = api("POST", "/agents", token, {
            "channel_id": channel["id"], "name": "Atendente Demo",
            "objective": "Atender clientes da barbearia e agendar horários.",
            "personality": "Cordial e objetiva.", "communication_tone": "Profissional",
            "appointments_enabled": True,
        })
        assert status == 201, agent
        step("channel_agent_api", channel=channel["id"], agent=agent["id"])

        # 3. Seed sintético existente (catálogo, FAQ, políticas, agenda básica).
        seeded = subprocess.run(
            [sys.executable, "scripts/seed_barbershop_knowledge_demo.py", "--email", EMAIL],
            capture_output=True, text=True, check=True,
        )
        step("seed_script", stdout=seeded.stdout.strip()[-400:])
        status, bases = api("GET", "/knowledge/bases", token)
        base = next(b for b in bases if b.get("is_primary")) if bases else None
        assert base, bases

        # 4. Reindexação estruturada pelo WORKER (job real Dramatiq + embeddings reais).
        status, queued = api("POST", f"/knowledge/bases/{base['id']}/structured-index", token)
        step("structured_index_requested", http=status, body=queued)

        def base_ready():
            _, current = api("GET", f"/knowledge/bases/{base['id']}", token)
            state = current.get("structured_index_status") if isinstance(current, dict) else None
            return current if state in {"ready", "failed"} else None
        indexed = wait_until(base_ready, 600, "índice estruturado")
        step("structured_index_worker", status=indexed.get("structured_index_status"),
             error=indexed.get("structured_index_error"))

        # 5. Documento sintético: processamento + indexação pelo worker.
        csv = ("servico,observacao\n"
               "Pigmentação de barba,Disponível apenas às quintas-feiras com hora marcada\n"
               "Estacionamento,Convênio com o Estacionamento Central na rua de trás\n").encode()
        boundary = uuid.uuid4().hex
        multipart = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
            f"filename=\"informacoes-extras.csv\"\r\nContent-Type: text/csv\r\n\r\n"
        ).encode() + csv + f"\r\n--{boundary}--\r\n".encode()
        status, document = api(
            "POST", f"/knowledge/bases/{base['id']}/documents", token, raw=multipart,
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
        assert status == 201, document
        # Mesmo fluxo da UI/testes: processamento é enfileirado por /reprocess (worker).
        status, queued_doc = api("POST", f"/knowledge/documents/{document['id']}/reprocess", token)
        assert status == 202, queued_doc

        def doc_state():
            _, current = api("GET", f"/knowledge/documents/{document['id']}", token)
            pending = current.get("index_status") in (None, "pending")
            if current.get("status") == "ready" and pending:
                api("POST", f"/knowledge/documents/{document['id']}/index", token)
            return current if current.get("index_status") in {"ready", "failed"} else None
        doc = wait_until(doc_state, 600, "documento indexado")
        step("document_worker", status=doc.get("status"), index_status=doc.get("index_status"))

        # Recuperação semântica real (embeddings locais) sobre o documento.
        status, hits = api("POST", f"/ai/agents/{agent['id']}/knowledge-search", token,
                           {"query": "onde posso parar o carro?", "limit": 3})
        step("semantic_search_document", http=status,
             top=[(h["original_filename"], round(h["score"], 3), h["content"][:80])
                  for h in hits] if status == 200 else hits)

        browser.goto(f"{WEB}/app/conhecimento/{base['id']}")
        browser.wait("document.body.innerText.length > 100", 20)
        time.sleep(1)
        browser.screenshot("03-base-conhecimento")

        # 6. Playground pela UI: pergunta com evidência e pergunta sem evidência.
        #    Aquecimento explícito (CPU): uma chamada pela API carrega o modelo e o cache
        #    do prefixo do prompt; registrada, não conta como resultado.
        questions = [] if args.skip_playground else [
            "Quanto custa o corte degradê?",
            "Vocês têm estacionamento por perto?",
            "Vocês aceitam pagamento em bitcoin?",
        ]
        started = time.monotonic()
        status, warm = api("POST", f"/ai/agents/{agent['id']}/playground", token,
                           {"message": "Olá, bom dia!"})
        step("playground_warmup_api", http=status, seconds=round(time.monotonic() - started, 1),
             warnings=(warm or {}).get("warnings") if isinstance(warm, dict) else warm)
        playground = []
        for index, question in enumerate(questions):
            browser.goto(f"{WEB}/app/funcionarios/{agent['id']}/playground")
            browser.wait("document.getElementById('playground-message')", 20)
            before = len(browser.requests)
            browser.fill("Mensagem de teste", question)
            started = time.monotonic()
            browser.js(
                "window.__pg = fetch; window.__pgResult = null;"
                "window.fetch = async (...a) => { const r = await window.__pg(...a);"
                " if (String(a[0]).includes('/playground')) { window.__pgResult ="
                " await r.clone().json(); } return r; }"
            )
            browser.click_button("Testar resposta")
            browser.wait("window.__pgResult !== null", 300)
            elapsed = round(time.monotonic() - started, 1)
            result = browser.js("window.__pgResult")
            time.sleep(0.5)
            browser.screenshot(f"04-playground-{index + 1}")
            playground.append({"question": question, "seconds": elapsed, "result": result})
            step("playground_ui", question=question, seconds=elapsed,
                 answer=(result or {}).get("answer", "")[:300],
                 sources=[s.get("title") for s in (result or {}).get("sources", [])],
                 warnings=(result or {}).get("warnings"), needs_human=(result or {}).get(
                     "needs_human"), new_requests=len(browser.requests) - before)
        if questions:
            (out / "playground.json").write_text(
                json.dumps(playground, ensure_ascii=False, indent=2)
            )

        # 7. Agenda pelo pipeline real: webhook SIMULADO assinado -> worker -> planner ->
        #    Scheduling Agent V2 -> outbox simulada. Sem conexão real com a Zernio.
        secret = os.environ["ZERNIO_WEBHOOK_SECRET"]
        account = f"account_c3_simulated_{RUN}"
        # Vínculo do canal à conta (normalmente feito pela Zernio online), só na base local.
        from app.core.database import engine
        from sqlalchemy import text as sql_text

        with engine.begin() as connection:
            connection.execute(
                sql_text(
                    "update channels set external_account_id = :a, is_active = true, "
                    "connection_status = 'connected', connection_updated_at = now() "
                    "where id = :i"
                ),
                {"a": account, "i": channel["id"]},
            )
        status, activated = api("POST", f"/agents/{agent['id']}/activate", token)
        step("agent_activate_api", http=status,
             status=activated.get("status") if isinstance(activated, dict) else activated)
        assert status == 200, activated
        conversation_id = None
        turns = ["Oi! Quero agendar um corte degradê amanhã à tarde.",
                 "Pode ser às 15h.", "Sim, pode confirmar. Meu nome é Cliente Sintético."]
        transcript = []
        for number, text in enumerate(turns, start=1):
            event = {
                "id": f"evt_c3_{RUN}_{number}", "event": "message.received",
                "message": {
                    "id": f"msg_c3_{RUN}_{number}", "conversationId": f"conv_c3_{RUN}",
                    "platform": "instagram", "platformMessageId": f"ig_c3_{RUN}_{number}",
                    "direction": "incoming", "text": text, "attachments": [],
                    "sender": {"id": f"ig_customer_c3_{RUN}", "name": "Cliente Sintético",
                               "username": "cliente_sintetico"},
                    "sentAt": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
                    "isRead": False,
                },
                "conversation": {"id": f"conv_c3_{RUN}", "status": "active"},
                "account": {"id": account, "platform": "instagram", "username": "barbearia_c3"},
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()),
            }
            raw = json.dumps(event, separators=(",", ":"), ensure_ascii=False).encode()
            signature = hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
            status, accepted = api("POST", "/webhooks/zernio", raw=raw, headers={
                "Content-Type": "application/json", "X-Zernio-Signature": signature,
                "X-Zernio-Event-Id": event["id"]})
            assert status == 202, (status, accepted)
            started = time.monotonic()

            def reply(number=number):
                nonlocal conversation_id
                _, conversations = api("GET", "/conversations", token)
                if not conversations:
                    return None
                conversation_id = conversations[0]["id"]
                _, messages = api("GET", f"/conversations/{conversation_id}/messages", token)
                outgoing = [m for m in messages if m.get("direction") == "outbound"]
                return messages if len(outgoing) >= number else None
            messages = wait_until(reply, 600, f"resposta do turno {number}")
            transcript.append({"in": text, "out": [m for m in messages
                                                    if m.get("direction") == "outbound"][-1],
                               "seconds": round(time.monotonic() - started, 1)})
            step("scheduling_turn", turn=number, seconds=transcript[-1]["seconds"],
                 reply=transcript[-1]["out"].get("content", "")[:300])
        (out / "scheduling-transcript.json").write_text(
            json.dumps(transcript, ensure_ascii=False, indent=2, default=str))
        status, appointments = api("GET", "/scheduling/appointments", token)
        step("appointments", http=status, items=appointments)
        status, deliveries = api("GET", "/conversations/outbox/deliveries", token)
        step("outbox_deliveries", http=status, items=deliveries)

        browser.goto(f"{WEB}/app/conversas/{conversation_id}")
        browser.wait("document.body.innerText.length > 100", 20)
        time.sleep(1)
        browser.screenshot("05-conversa-simulada")
        browser.goto(f"{WEB}/app/agendamentos")
        browser.wait("document.body.innerText.length > 100", 20)
        time.sleep(1)
        browser.screenshot("06-agendamentos")

        # 8. Isolamento multi-tenant: outra empresa não vê nada da primeira.
        status, other = api("POST", "/auth/signup", body={
            "company_name": "Outra Empresa C3", "owner_name": "Outro Operador",
            "email": f"outra.c3.{RUN}@example.com", "password": PASSWORD})
        other_token = other["access_token"]
        isolation = {
            "bases": api("GET", "/knowledge/bases", other_token)[1],
            "conversations": api("GET", "/conversations", other_token)[1],
            "appointments": api("GET", "/scheduling/appointments", other_token)[1],
            "agent_of_first_company": api("POST", f"/agents/{agent['id']}/playground".replace(
                "/agents", "/ai/agents"), other_token, {"message": "oi"})[0],
        }
        step("tenant_isolation", **{k: (v if isinstance(v, int) else len(v))
                                     for k, v in isolation.items()})
    finally:
        hosts = sorted({urlsplit(url).hostname or url.split(":")[0] for url in browser.requests})
        external = [h for h in hosts if h not in LOOPBACK and h not in {"", "data", "blob"}]
        report["browser_request_hosts"] = hosts
        report["browser_external_hosts"] = external
        report["browser_request_count"] = len(browser.requests)
        (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2,
                                                    default=str))
        print(json.dumps({"browser_hosts": hosts, "external": external}), flush=True)
        browser.close()
    return 0 if not report["browser_external_hosts"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
