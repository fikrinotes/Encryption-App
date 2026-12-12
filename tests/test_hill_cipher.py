"""Tests. Run with:  python -m unittest discover tests

The Word/PowerPoint/Excel tests use python-docx, python-pptx and openpyxl
when they are installed, and are skipped otherwise.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import hill_cipher as hc  # noqa: E402

try:
    import docx
    import openpyxl
    import pptx
    HAS_OFFICE_LIBS = True
except ImportError:
    HAS_OFFICE_LIBS = False

PW = "Rahasia 123!"


def shape(text: str) -> str:
    """Text with every letter replaced by a/A - the 'look' of the text."""
    return re.sub(r"[a-z]", "a", re.sub(r"[A-Z]", "A", text))


class Letters(unittest.TestCase):
    def test_roundtrip_and_look(self):
        text = "Hello, World!\r\n  Baris 2:\tHarga Rp 15.000 (diskon 20%)\n\nÄÖÜ 😀 x"
        enc = hc.encrypt_text(text, PW)
        self.assertNotEqual(enc, text)
        self.assertEqual(len(enc), len(text))
        self.assertEqual(shape(enc), shape(text))  # case, spaces, digits, symbols kept
        self.assertEqual(hc.decrypt_text(enc, PW), text)

    def test_same_word_encrypts_differently(self):
        enc = hc.encrypt_text("cat cat cat cat", "key")
        self.assertGreater(len(set(enc.split())), 1)

    def test_wrong_password_gives_wrong_text(self):
        enc = hc.encrypt_text("secret message", "right")
        self.assertNotEqual(hc.decrypt_text(enc, "wrong"), "secret message")

    def test_matrix_inverses(self):
        import numpy as np
        self.assertTrue((hc.KEY_MATRIX @ hc.INVERSE_KEY_26 % 26 == np.eye(2)).all())
        self.assertTrue((hc.KEY_MATRIX @ hc.INVERSE_KEY_256 % 256 == np.eye(2)).all())


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def roundtrip(self, src: Path):
        enc = hc.encrypt_file(src, PW)
        self.assertTrue(hc.is_encrypted_file(enc))
        dec = hc.decrypt_file(enc, PW)
        self.assertEqual(dec.suffix, src.suffix)
        return enc, dec

    def test_text_file(self):
        src = self.dir / "note.txt"
        src.write_bytes("Halo Dunia!\r\nBaris kedua, 123.\n".encode("utf-8"))
        enc, dec = self.roundtrip(src)
        self.assertEqual(enc.name, "note - encrypted.txt")
        self.assertEqual(dec.name, "note - decrypted.txt")
        self.assertEqual(shape(enc.read_text("utf-8")), shape(src.read_text("utf-8")))
        self.assertNotEqual(enc.read_bytes(), src.read_bytes())
        self.assertEqual(dec.read_bytes(), src.read_bytes())

    def test_text_file_utf16_and_latin1(self):
        for name, data in (("u16.txt", "Grüße aus Jakarta\r\n".encode("utf-16")),
                           ("l1.txt", "caf\xe9 au lait".encode("latin-1"))):
            src = self.dir / name
            src.write_bytes(data)
            _, dec = self.roundtrip(src)
            self.assertEqual(dec.read_bytes(), data)

    def test_raw_ooxml_keeps_structure(self):
        """Without extra libraries: only <x:t> text changes, markup stays."""
        src = self.dir / "raw.docx"
        xml = ('<?xml version="1.0"?><w:document xmlns:w="w"><w:body><w:p>'
               '<w:r><w:rPr><w:b/></w:rPr><w:t xml:space="preserve">Tom &amp; Jerry &lt;3 </w:t></w:r>'
               '<w:r><w:tab/><w:t/><w:instrText> HYPERLINK "http://x.y" </w:instrText>'
               '<w:t>Selesai.</w:t></w:r></w:p></w:body></w:document>')
        with zipfile.ZipFile(src, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", xml)
            z.writestr("word/media/image1.png", os.urandom(3000))
        enc, dec = self.roundtrip(src)
        with zipfile.ZipFile(enc) as z:
            names = z.namelist()
            enc_xml = z.read("word/document.xml").decode()
            self.assertEqual(z.read("word/media/image1.png"),
                             zipfile.ZipFile(src).read("word/media/image1.png"))
        self.assertEqual(names, ["[Content_Types].xml", "word/document.xml",
                                 "word/media/image1.png"])
        self.assertNotIn("Jerry", enc_xml)
        self.assertIn(' HYPERLINK "http://x.y" ', enc_xml)  # field codes untouched
        self.assertIn("<w:tab/><w:t/>", enc_xml)
        self.assertIn(" &amp; ", enc_xml)
        self.assertIn(" &lt;3 ", enc_xml)
        with zipfile.ZipFile(dec) as z:
            self.assertEqual(z.read("word/document.xml").decode(), xml)

    @unittest.skipUnless(HAS_OFFICE_LIBS, "python-docx/python-pptx/openpyxl not installed")
    def test_word(self):
        src = self.dir / "laporan.docx"
        d = docx.Document()
        d.add_heading("Laporan Bulanan", 0)
        p = d.add_paragraph("Penjualan naik ")
        p.add_run("25%").bold = True
        p.add_run(" bulan ini.").italic = True
        t = d.add_table(rows=2, cols=2)
        t.cell(0, 0).text, t.cell(1, 1).text = "Produk", "Harga Rp 10.000"
        d.sections[0].header.paragraphs[0].text = "Rahasia Perusahaan"
        d.save(src)

        enc, dec = self.roundtrip(src)
        self.assertEqual(enc.name, "laporan - encrypted.docx")
        orig, scr, back = docx.Document(src), docx.Document(enc), docx.Document(dec)
        texts = lambda doc: [p.text for p in doc.paragraphs]  # noqa: E731
        self.assertNotEqual(texts(scr), texts(orig))
        self.assertEqual([shape(x) for x in texts(scr)], [shape(x) for x in texts(orig)])
        self.assertEqual(texts(back), texts(orig))
        self.assertTrue(scr.paragraphs[1].runs[1].bold)
        self.assertTrue(scr.paragraphs[1].runs[2].italic)
        self.assertEqual(scr.paragraphs[0].style.name, "Title")
        self.assertNotEqual(scr.sections[0].header.paragraphs[0].text, "Rahasia Perusahaan")
        self.assertEqual(back.tables[0].cell(1, 1).text, "Harga Rp 10.000")

    @unittest.skipUnless(HAS_OFFICE_LIBS, "python-docx/python-pptx/openpyxl not installed")
    def test_powerpoint(self):
        src = self.dir / "slides.pptx"
        prs = pptx.Presentation()
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = "Rencana Proyek"
        s.placeholders[1].text = "Langkah pertama\nLangkah kedua"
        s.notes_slide.notes_text_frame.text = "Catatan pembicara"
        prs.save(src)

        enc, dec = self.roundtrip(src)
        title = lambda p: p.slides[0].shapes.title.text  # noqa: E731
        scr, back = pptx.Presentation(enc), pptx.Presentation(dec)
        self.assertNotEqual(title(scr), "Rencana Proyek")
        self.assertEqual(shape(title(scr)), shape("Rencana Proyek"))
        self.assertEqual(title(back), "Rencana Proyek")
        self.assertEqual(back.slides[0].notes_slide.notes_text_frame.text, "Catatan pembicara")

    @unittest.skipUnless(HAS_OFFICE_LIBS, "python-docx/python-pptx/openpyxl not installed")
    def test_excel(self):
        src = self.dir / "data.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws["A1"], ws["B1"], ws["A2"], ws["B2"], ws["B3"] = "Nama", "Nilai", "Budi", 95, "=SUM(B2:B2)"
        wb.save(src)

        enc, dec = self.roundtrip(src)
        scr = openpyxl.load_workbook(enc).active
        back = openpyxl.load_workbook(dec).active
        self.assertNotEqual(scr["A2"].value, "Budi")
        self.assertEqual(shape(scr["A2"].value), "Aaaa")
        self.assertEqual(scr["B2"].value, 95)              # numbers untouched
        self.assertEqual(scr["B3"].value, "=SUM(B2:B2)")   # formulas untouched
        self.assertEqual([c.value for c in back[1]], ["Nama", "Nilai"])

    def test_office_wrong_password_and_double_encrypt(self):
        src = self.dir / "raw.pptx"
        with zipfile.ZipFile(src, "w") as z:
            z.writestr("ppt/slides/slide1.xml", "<p:sld><a:t>Hai</a:t></p:sld>")
        enc = hc.encrypt_file(src, "right")
        with self.assertRaises(hc.CipherError):
            hc.decrypt_file(enc, "wrong")
        with self.assertRaises(hc.CipherError):
            hc.encrypt_file(enc, "right")
        with self.assertRaises(hc.CipherError):
            hc.decrypt_file(src, "right")  # never encrypted

    def test_other_files_fall_back_to_whole_file(self):
        for name, data in (("photo.png", os.urandom(10_001)), ("empty.pdf", b"")):
            src = self.dir / name
            src.write_bytes(data)
            enc, dec = self.roundtrip(src)
            self.assertEqual(enc.name, f"{name} - encrypted.txt")
            self.assertEqual(dec.read_bytes(), data)
        with self.assertRaises(hc.CipherError):
            hc.decrypt_file(enc, "wrong")

    def test_no_overwrite(self):
        src = self.dir / "a.txt"
        src.write_text("x")
        self.assertNotEqual(hc.encrypt_file(src, "p"), hc.encrypt_file(src, "p"))


if __name__ == "__main__":
    unittest.main()
