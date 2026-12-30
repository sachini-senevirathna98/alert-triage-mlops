"""Draws docs/architecture.svg."""
import os

W, H, BW, BH = 1540, 790, 172, 62
out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Helvetica, Arial, sans-serif">',
       '<defs>' + "".join(f'<marker id="{n}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
                          for n, c in [("g", "#475569"), ("r", "#b91c1c"), ("o", "#b45309")]) + '</defs>',
       f'<rect width="{W}" height="{H}" fill="white"/>']
COL = {"g": "#475569", "r": "#b91c1c", "o": "#b45309"}


def band(y, h, title, fill, edge):
    out.append(f'<rect x="10" y="{y}" width="{W-20}" height="{h}" rx="14" fill="{fill}" stroke="{edge}"/>'
               f'<text x="26" y="{y+28}" font-size="18" font-weight="bold" fill="#1e293b">{title}</text>')


def box(x, y, *lines, c="g"):
    out.append(f'<rect x="{x-BW/2}" y="{y-BH/2}" width="{BW}" height="{BH}" rx="10" fill="white" stroke="{COL[c]}" stroke-width="1.6"/>')
    for i, t in enumerate(lines):
        yy = y + 5 + (i - (len(lines) - 1) / 2) * 20
        out.append(f'<text x="{x}" y="{yy}" text-anchor="middle" font-size="15" fill="{"#0f172a" if c == "g" else COL[c]}">{t}</text>')


def arrow(pts, c="g", dash=False, both=False):
    d = "M" + " L".join(f"{x} {y}" for x, y in pts)
    out.append(f'<path d="{d}" fill="none" stroke="{COL[c]}" stroke-width="1.8" marker-end="url(#{c})"'
               + (f' marker-start="url(#{c})"' if both else "") + (' stroke-dasharray="6 5"' if dash else "") + "/>")


def label(x, y, t, c="g", anchor="middle"):
    out.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="14" fill="{COL[c]}">{t}</text>')


X = [110, 330, 550, 770, 990, 1210, 1430]
h = BW / 2
band(10, 220, "1. Train and register: GitHub workflow 2, AWS Step Functions and Lambda", "#eff6ff", "#93c5fd")
Y = 170
for x, t in zip(X[:4], [("Synthetic data", "in S3"), ("Check data and", "split by time"), ("Train", "Random Forest"), ("Evaluate on", "unseen test data")]):
    box(x, Y, *t)
for a, b in zip(X[:3], X[1:4]):
    arrow([(a + h, Y), (b - h, Y)])
arrow([(X[3] + h, Y), (X[4] - 68, Y)])
gx = X[4]
out.append(f'<path d="M{gx} {Y-44}L{gx+68} {Y}L{gx} {Y+44}L{gx-68} {Y}Z" fill="white" stroke="#475569" stroke-width="1.6"/>')
out.append(f'<text x="{gx}" y="{Y-3}" text-anchor="middle" font-size="15">Quality</text><text x="{gx}" y="{Y+16}" text-anchor="middle" font-size="15">gate</text>')
box(X[5], Y, "SageMaker Registry", "pending approval")
arrow([(gx + 68, Y), (X[5] - h, Y)]); label(gx + 92, Y - 8, "pass")
box(X[5], 80, "Rejected", "not registered", c="r")
arrow([(gx, Y - 44), (gx, 80), (X[5] - h, 80)], "r"); label(gx + 50, 72, "fail", "r")

band(250, 175, "2. Approve and deploy: GitHub workflow 3, a separate role", "#f0fdf4", "#86efac")
Y = 335
box(X[5], Y, "A person approves", "the version"); box(X[4], Y, "Deploy approved", "version only")
box(X[3], Y, "SageMaker", "serverless endpoint"); box(X[2], Y, "Check version", "and smoke test")
arrow([(X[5], 201), (X[5], Y - 31)])
for a, b in [(5, 4), (4, 3), (3, 2)]:
    arrow([(X[a] - h, Y), (X[b] + h, Y)])
arrow([(X[2], Y - 31), (X[2], 290), (X[4], 290), (X[4], Y - 31)], dash=True)
label(890, 283, "failed: previous version goes back")

band(445, 335, "3. Triage an alert: API Gateway and Lambda", "#fffbeb", "#fcd34d")
Y = 565
for x, t in zip(X, [("Monitoring tool", "or engineer"), ("API Gateway", "unsigned = 403"), ("Check the input", "bad input = 400"),
                    ("ML model:", "actionable?"), ("Remove", "personal data"), ("Bedrock Nova 2 Lite", "with guardrail"), ("Validate", "the answer")]):
    box(x, Y, *t)
for a, b in zip(X[:6], X[1:]):
    arrow([(a + h, Y), (b - h, Y)])
arrow([(X[3], 366), (X[3], Y - 31)], both=True); label(X[3] + 12, 470, "signed call", anchor="start")
label(880, Y - 58, "yes, or"); label(880, Y - 40, "model down")
Y2 = 710
box(X[3], Y2, "Log only"); arrow([(X[3], Y + 31), (X[3], Y2 - 31)]); label(X[3] + 12, 645, "no", anchor="start")
box(X[5], Y2, "Template summary", "(safe fallback)", c="o"); box(X[6], Y2, "Page on-call", "with summary")
arrow([(X[5] - 30, Y + 31), (X[5] - 30, Y2 - 31)], "o"); label(X[5] - 40, 645, "error, timeout or block", "o", "end")
arrow([(X[6] - 50, Y + 31), (X[5] + 50, Y2 - 31)], "o"); label(X[5] + 45, 622, "rejected", "o")
arrow([(X[6], Y + 31), (X[6], Y2 - 31)]); label(X[6] + 10, 645, "valid", anchor="start")
arrow([(X[5] + h, Y2), (X[6] - h, Y2)])
out.append("</svg>")
here = os.path.dirname(os.path.abspath(__file__))
with open(f"{here}/architecture.svg", "w") as fh:
    fh.write("\n".join(out))
