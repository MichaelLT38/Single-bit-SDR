"""Render the PDF and a PNG preview of each page (for checking the layout)."""
import make_schematic as m
from matplotlib.backends.backend_pdf import PdfPages
_save = PdfPages.savefig
n = [0]
def save(self, fig=None, **kw):
    n[0] += 1
    fig.savefig(f"preview_p{n[0]}.png", dpi=110)
    return _save(self, fig, **kw)
PdfPages.savefig = save
m.OUT = "upduino-am-radio-wiring.pdf"
m.main()
