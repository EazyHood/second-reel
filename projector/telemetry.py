"""Sentry SDK 3.1.0 setup. Offline by default. No messages or machine context."""

import json
from contextlib import contextmanager

import sentry_sdk
from sentry_sdk.transport import HttpTransport, Transport

from .model import MODEL

AGENT = "Second Reel"
CALLS = {"read_programme", "check_connection", "find_connections"}
NAMES = {"invoke_agent " + AGENT, "chat " + MODEL} | {"execute_tool " + n for n in CALLS}
ATTRIBUTES = set(
    """
sentry.op sentry.origin sentry.trace_lifecycle sentry.segment.id sentry.segment.name
sentry.segment.name.source sentry.sdk.name sentry.sdk.version sentry.platform
sentry.environment sentry.release
gen_ai.operation.name gen_ai.agent.name gen_ai.provider.name gen_ai.request.model
gen_ai.response.model gen_ai.usage.input_tokens gen_ai.usage.output_tokens
gen_ai.cost.input_tokens gen_ai.cost.output_tokens gen_ai.cost.total_tokens
gen_ai.tool.name gen_ai.conversation.id
reel.case reel.policy reel.stop reel.call_count reel.film reel.candidates
reel.valid reel.reason reel.door_slack_min reel.bus_slack_min reel.pass reel.run
""".split()
)


def clean(span, hint):
    if span.get("name") not in NAMES:
        return None
    span["attributes"] = {k: v for k, v in span["attributes"].items() if k in ATTRIBUTES}
    return span


def examine(envelope):
    checked = []
    for item in envelope.items:
        if item.type != "span":
            raise ValueError("Unexpected envelope item")
        payload = json.loads(item.get_bytes())
        for s in payload["items"]:
            a = s["attributes"]
            if set(a) - ATTRIBUTES or s["name"] not in NAMES:
                raise ValueError("Unexpected attribute")
            if "gen_ai.operation.name" not in a or "reel.policy" not in a:
                raise ValueError("Missing attribution")
            raw = json.dumps(a).lower()
            if any(
                k in raw
                for k in [
                    "@",
                    "https://",
                    "file:",
                    "localhost",
                    "password",
                    "bearer ",
                    "users/",
                    "users\\",
                    "command_args",
                ]
            ):
                raise ValueError("Unexpected metadata")
            checked.append(s)
    return checked


class Recorder(Transport):
    def __init__(self, options=None):
        super().__init__(options)
        self.spans = []

    def capture_envelope(self, envelope):
        self.spans.extend(examine(envelope))


class Gate(HttpTransport):
    def capture_envelope(self, envelope):
        examine(envelope)
        super().capture_envelope(envelope)


def setup(dsn=None):
    offline = Recorder()
    # A dummy local DSN plus a recording transport makes the no-DSN mode
    # observable in tests. It does not open a network connection.
    sentry_sdk.init(
        dsn=dsn or "https://00000000000000000000000000000000@localhost/1",
        transport=Gate if dsn else offline,
        environment="festival-fixtures",
        server_name="projector",
        release="second-reel-1.0",
        sample_rate=0.0,
        default_integrations=False,
        auto_enabling_integrations=False,
        auto_session_tracking=False,
        send_client_reports=False,
        max_breadcrumbs=0,
        traces_sample_rate=1.0,
        enable_backpressure_handling=False,
        data_collection={
            "user_info": False,
            "gen_ai": {"inputs": False, "outputs": False},
            "http_bodies": [],
            "stack_frame_variables": False,
            "frame_context_lines": 0,
        },
        before_send=lambda event, hint: None,
        before_send_span=clean,
    )
    return None if dsn else offline


def flush():
    sentry_sdk.flush(timeout=20)


class Trace:
    def __init__(self, case, policy, run):
        self.base = {
            "reel.case": case,
            "reel.policy": policy,
            "reel.run": run,
            "gen_ai.conversation.id": "double-" + run + "-" + policy + "-" + case,
            "gen_ai.agent.name": AGENT,
        }

    def span(self, op, name, attrs=None):
        full = op + " " + name
        if full not in NAMES:
            raise ValueError("Unknown step")
        return sentry_sdk.start_span(
            name=full,
            attributes={
                **self.base,
                "sentry.op": "gen_ai." + op,
                "gen_ai.operation.name": op,
                **(attrs or {}),
            },
        )

    @contextmanager
    def root(self):
        # CLI jobs run in a long-lived process. Give each visitor a new
        # propagation context without changing the following visitor's scope.
        with sentry_sdk.isolation_scope():
            sentry_sdk.new_trace()
            with self.span("invoke_agent", AGENT) as root:
                yield root

    def tool(self, name):
        return self.span("execute_tool", name, {"gen_ai.tool.name": name})

    def chat(self):
        return self.span(
            "chat",
            MODEL,
            {"gen_ai.provider.name": "huggingface", "gen_ai.request.model": MODEL},
        )

    @staticmethod
    def tokens(span, x, y):
        span.set_attributes(
            {
                "gen_ai.response.model": MODEL,
                "gen_ai.usage.input_tokens": x,
                "gen_ai.usage.output_tokens": y,
                # Provider billing only. No external inference service is called.
                "gen_ai.cost.input_tokens": 0.0,
                "gen_ai.cost.output_tokens": 0.0,
                "gen_ai.cost.total_tokens": 0.0,
            }
        )
