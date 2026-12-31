"""Made up sessions with a known answer: the bot must take the textbook trade, lose the failed one, and ignore noise."""
from flow_core import Absorption, Params
import random
def session(kind, seed=1):
    r = random.Random(seed); s = Absorption(); px = 7010.0; ev = []; t = 0
    def feed(sec, tgt, buy, sell):
        nonlocal px, t
        a = px
        for i in range(sec): px = a + (tgt - a) * (i + 1) / sec + r.gauss(0, .05); ev.extend(s.step(t, round(px * 4) / 4, buy * r.uniform(.5, 1.5), sell * r.uniform(.5, 1.5))); t += 1
    for m in range(45): feed(60, 7010 - m * .2 + (.8 if m % 2 else 0), 10 + 2 * (m % 3), 11 + 2 * ((m + 1) % 3))
    if kind == "noise": feed(1200, px, 10, 10); return ev
    feed(60, 7000, 10, 14); feed(60, 7000, 8, 90)                          # heavy selling, price holds
    if kind == "short setup fails": feed(60, 6997, 5, 60); return ev
    feed(60, 7001.75, 40, 12); feed(600, 7012 if kind == "win" else 6996, 20 if kind == "win" else 8, 10 if kind == "win" else 30); return ev
k = lambda e: [x[0] for x in e]
w = session("win"); assert "setup" in k(w) and "enter" in k(w), k(w); x = [e for n, e in w if n == "exit"][0]; assert x["side"] == 1 and x["why"] == "target" and x["pts"] > 0, x
l = session("lose"); x = [e for n, e in l if n == "exit"][0]; assert x["why"] == "stop" and x["pts"] < 0, x
f = session("short setup fails"); assert "enter" not in k(f), k(f)
assert "enter" not in k(session("noise"))
print("ALL OK: takes the textbook trade, stops out the failed one, no trade without confirmation, no trade in noise")
