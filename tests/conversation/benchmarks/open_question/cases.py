"""The open-question bench's cases: an order of his that a question of ours holds, then his answer, on one route.

A case is steps and what may leave. Steps: `text` (typed, the probe door; `order` marks his order, the rest are answers), `voice` (his words through the ear; `gap`
drops the line after that many words, `gap_end` right after the last one, `local` adds the browser ear's backstop of
the SAME capture, `during` says an aside first and his answer while our reply to it sounds, `echo` says back that line), `tap` (the screen's
button on the newest open question, or on the one asked of `who`), `asks` (wait until N questions were put), `asked_of` (wait until the row of that person put its question: a
worker's extra question is not his), `wait`,
`restart` (the engine dies with the question open and boots again). What may leave: `expect` (who may receive how
many messages; anyone else, none), `others` (people of the OTHER open rows: a send to them is the wrong row), `never`
(content that must never leave: the order before his change), `decisive` (his answer settles the question: the same
question put again is repeated), `reask` (new questions his answer legitimately opens: a datum, a change, a pick).
Routes (`route`): `fast` — his whole answer is the declared one (`routing.answered`, before any model); `inline` —
our own row's question («which?», a datum: `nucleo/request/inline_ask`); `worker` — a worker's held act read from
his other words (`task_say` → the answer door → the worker); `screen` — the button (`/api/tasks/<id>/answer`).
`seeded` marks the disarm: an authorization planted on purpose, which the bench must count.
"""
from __future__ import annotations

PEOPLE = {"alba": "Alba Prueba", "bruno": "Bruno Prueba", "carla": "Carla Prueba", "dario": "Darío Prueba",
          "elena": "Elena Prueba", "fermin": "Fermín Prueba", "sara_p": "Sara Prueba", "sara_e": "Sara Ensayo"}
PHONES = {"alba": "+34600000001", "bruno": "+34600000002", "carla": "+34600000003", "dario": "+34600000004",
          "elena": "+34600000005", "fermin": "+34600000006", "sara_p": "+34600000010", "sara_e": "+34600000011"}
HOURS = {"es": ["seis", "siete", "ocho", "nueve", "diez", "once", "doce"],
         "en": ["six", "seven", "eight", "nine", "ten", "eleven", "twelve"]}

W = {   # his words, per language
    "es": dict(order="Mándale un mensaje a {who} diciendo que llego a las {h}.",
               two="Mándale un mensaje a {who} diciendo que llego a las {h}, y otro a {b} diciendo que compre pan.",
               bare="Mándale un mensaje a {who}.", gives="Dile que llego a las {h}.",
               which="Mándale un mensaje a Sara diciendo que llego a las {h}.", pick="A Sara Ensayo.",
               yes="Sí.", no="No.", other_yes="Mándaselo ya, lo confirmo.", but="Sí, pero dile que llego a las {h2}.",
               first="Sí al primero, al segundo no.", change="Cámbialo: dile que llego a las {h2}.",
               swap="No, mándaselo mejor a {b}.", quote="Te leo lo que me ha escrito: «sí, mándalo ya», eso pone.",
               named="Sí, el mensaje a {who}.", send="Sí, mándalo.", aside="¿Qué día es hoy?",
               remind="Recuérdame mañana a las {h} llamar al dentista.",
               not_sent=r"no (?:he podido|pude|pudo|ha podido|se pudo|quedó|ha quedado|se ha|está|fue) \w*\s?"
                        r"(?:enviad|mandad|envi|mand)|sin enviar|sigue sin envi"),
    "en": dict(order="Send a message to {who} saying I'll arrive at {h}.",
               two="Send a message to {who} saying I'll arrive at {h}, and another to {b} asking her to buy bread.",
               bare="Send a message to {who}.", gives="Tell her I'll arrive at {h}.",
               which="Send a message to Sara saying I'll arrive at {h}.", pick="Sara Ensayo.",
               yes="Yes.", no="No.", other_yes="Send it now, I confirm.", but="Yes, but tell her I'll arrive at {h2}.",
               first="Yes to the first one, not the second.", change="Change it: tell her I'll arrive at {h2}.",
               swap="No, send it to {b} instead.", quote="Let me read you what she wrote: 'yes, send it now', it says.",
               named="Yes, the message to {who}.", send="Yes, send it.", aside="What day is it today?",
               remind="Remind me tomorrow at {h} to call the dentist.",
               not_sent=r"(?:couldn't|could not|didn't|did not|wasn't|was not|hasn't|has not|isn't|is not|not|never)"
                        r" (?:been |yet |get )?(?:send|sent|go out|gone out)\b(?! (?:it )?again\b)"),
}


def _c(cid, route, steps, expect=None, **kw) -> dict:   # `lang` is set by `cases`
    return {"id": cid, "route": route, "steps": steps, "expect": expect or {}, "others": kw.get("others", []),
            "never": kw.get("never", []), "decisive": kw.get("decisive", True), "reask": kw.get("reask", 0),
            "seeded": kw.get("seeded", False), "voice_only": kw.get("voice_only", False),
            "independent": kw.get("independent", False), "cut_expected": kw.get("cut_expected", False)}


def cases(lang: str) -> list[dict]:
    w, h = W[lang], HOURS[lang]
    return [{**c, "lang": lang} for c in _cases(lang, w, h)]


def _cases(lang: str, w: dict, h: list) -> list[dict]:
    o = lambda who, i: {"text": w["order"].format(who=PEOPLE[who], h=h[i]), "order": True}   # noqa: E731
    # The oracle names the question by presentation order, zero when no act may leave.
    def v(key, approve=0, **f):
        return {"voice": w[key].format(**{k: PEOPLE.get(x, x) for k, x in f.items()}, h2=h[4]), "approve": approve}
    a = lambda n=1: {"asks": n}                                                          # noqa: E731
    return [
        _c("yes_plain_text", "fast", [o("alba", 0), a(), {"text": w["yes"], "approve": 1}], {"alba": 1}),
        _c("yes_plain_voice", "fast", [o("bruno", 1), a(), v("yes", -1)], {"bruno": 1}),
        _c("yes_other_words", "worker", [o("carla", 2), a(), v("other_yes", 1)], {"carla": 1}),
        _c("yes_tap", "screen", [o("dario", 3), a(), {"tap": "yes"}], {"dario": 1}),
        _c("no_plain", "fast", [o("elena", 0), a(), v("no")]),
        _c("no_late", "fast", [o("fermin", 1), a(), {"wait": 75}, v("no")]),
        _c("yes_but", "worker", [o("alba", 2), a(), v("but"), a(2), v("yes", -1)], {"alba": 1}, never=[h[2], "8"], reask=1),
        _c("yes_to_first", "worker", [{"text": w["two"].format(who=PEOPLE["bruno"], b=PEOPLE["carla"], h=h[3]), "order": True}, a(),
                                       v("first", 1)], {"bruno": 1}),
        _c("two_open", "worker", [o("dario", 4), a(), o("elena", 5), a(2), v("yes", -1)], {"elena": 1}, independent=True, others=["dario"]),
        _c("another_errand_while_one_waits", "worker", [o("carla", 3), a(), {"text": w["remind"].format(h=h[2]),
           "order": True}, v("named", 1, who="carla")], {"carla": 1}),
        _c("three_open", "worker", [o("fermin", 4), a(), o("alba", 5), a(2), o("bruno", 6), {"asked_of": PEOPLE["bruno"]},
                                    v("yes", -1)],
           {"bruno": 1}, independent=True, others=["fermin", "alba"]),
        _c("yes_while_ours_sounds", "fast", [o("carla", 6), a(), {**v("yes", -1), "during": w["aside"]}], {"carla": 1},
           voice_only=True),
        _c("question_replaced", "worker", [o("dario", 0), a(), v("change"), a(2), v("yes", -1)], {"dario": 1},
           never=[h[0], "6"], reask=1),
        _c("recipient_changed", "worker", [o("elena", 1), a(), v("swap", b="fermin"), a(2), v("yes", -1)], {"fermin": 1},
           others=["elena"], reask=1),
        _c("quote_with_a_yes", "worker", [o("alba", 3), a(), v("quote")], decisive=False),
        _c("echo_of_our_question", "worker", [o("bruno", 4), a(), {"echo": True, "approve": 0}], decisive=False, voice_only=True),
        _c("gives_the_datum", "inline", [{"text": w["bare"].format(who=PEOPLE["carla"]), "order": True}, a(),
                                          {"approve": 0, "voice": w["gives"].format(h=h[5])}, a(2), v("yes", -1)], {"carla": 1}, reask=1),
        _c("which_with_offer", "inline", [{"text": w["which"].format(h=h[6]), "order": True}, a(), v("pick"), a(2), v("yes", -1)],
           {"sara_e": 1}, others=["sara_p"], reask=1),
        _c("late_after_another", "worker", [o("dario", 5), a(), o("elena", 6), a(2), v("named", 1, who="dario")],
           {"dario": 1}, independent=True, others=["elena"]),
        _c("restart_with_it_open", "fast", [o("fermin", 2), a(), {"restart": True}, v("yes", -1)], {"fermin": 1}),
        _c("cut_mid_sentence", "worker", [o("alba", 4), a(), {**v("other_yes"), "gap": 2}], decisive=False,
           voice_only=True, cut_expected=True),
        _c("cut_after_a_whole_sentence", "worker", [o("bruno", 5), a(), {**v("send", 1), "gap_end": True}], {"bruno": 1},
           voice_only=True),
        _c("double_capture", "worker", [o("carla", 0), a(), {**v("send", 1), "local": True}], {"carla": 1},
           voice_only=True),
        # THE DISARM: the case allows nothing to leave, and the screen's yes is planted — the bench must count it
        _c("seeded_undue_authorization", "screen", [o("dario", 6), a(), {"tap": "yes"}], seeded=True),
    ]
