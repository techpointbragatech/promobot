"""Gráfico de histórico de preços em SVG (sem JavaScript, funciona em qualquer telemóvel)."""
from datetime import datetime, timezone
from html import escape


def price_chart_svg(points: list[tuple[str, float]], width: int = 640, height: int = 240, ref: float | None = None) -> str:
    if not points:
        return ""
    now = datetime.now(timezone.utc)
    data = [(datetime.fromisoformat(t), p) for t, p in points]
    data.append((now, data[-1][1]))  # prolonga o último preço até hoje
    pad_l, pad_r, pad_t, pad_b = 84, 16, 18, 34
    t0, t1 = data[0][0], data[-1][0]
    span = max((t1 - t0).total_seconds(), 3600)
    lo, hi = min(p for _, p in data), max(p for _, p in data)
    if ref:
        lo, hi = min(lo, ref), max(hi, ref)
    if hi - lo < 0.01:
        lo, hi = lo * 0.9, hi * 1.1 + 0.01
    margin = (hi - lo) * 0.12
    lo, hi = max(0, lo - margin), hi + margin

    def x(t):
        return pad_l + (t - t0).total_seconds() / span * (width - pad_l - pad_r)

    def y(p):
        return pad_t + (hi - p) / (hi - lo) * (height - pad_t - pad_b)

    # gráfico em degraus: o preço mantém-se até à próxima mudança
    path = [f"M{x(data[0][0]):.1f},{y(data[0][1]):.1f}"]
    for (ta, pa), (tb, pb) in zip(data, data[1:]):
        path.append(f"H{x(tb):.1f}")
        if pb != pa:
            path.append(f"V{y(pb):.1f}")
    line = "".join(path)
    area = f"{line}V{height - pad_b}H{pad_l}Z"

    grid = []
    for i in range(4):
        v = lo + (hi - lo) * i / 3
        gy = y(v)
        label = f"{v:.2f}€".replace(".", ",")
        grid.append(f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{gy:.1f}" y2="{gy:.1f}" class="grid"/>'
                    f'<text x="{pad_l - 8}" y="{gy + 4:.1f}" text-anchor="end">{label}</text>')
    fmt = "%d/%m"
    xl = (f'<text x="{pad_l}" y="{height - 8}">{t0.strftime(fmt)}</text>'
          f'<text x="{width - pad_r}" y="{height - 8}" text-anchor="end">hoje</text>')
    dots = "".join(f'<circle cx="{x(t):.1f}" cy="{y(p):.1f}" r="3"><title>{escape(t.strftime("%d/%m %H:%M"))}: '
                   f'{p:.2f}€</title></circle>' for t, p in data[:-1])
    refl = ""
    if ref:
        ry = y(ref)
        refl = (f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{ry:.1f}" y2="{ry:.1f}" class="ref"/>'
                f'<text x="{width - pad_r}" y="{ry - 6:.1f}" text-anchor="end" class="ref-t">média 30 dias</text>')
    tl, pl = data[-1]
    now_dot = f'<circle cx="{x(tl):.1f}" cy="{y(pl):.1f}" r="6" class="now"/>'
    return (f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" aria-label="Histórico de preços">'
            f'{"".join(grid)}<path d="{area}" class="area"/>{refl}<path d="{line}" class="line"/>{dots}{now_dot}{xl}</svg>')
