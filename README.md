# Encryption App (Hill Cipher)

A modern desktop app (Python + [CustomTkinter](https://github.com/TomSchimansky/CustomTkinter)) that encrypts documents with a password **while keeping their look**. An encrypted Word file is still a Word file that opens normally, with the same layout, fonts, colours, tables and pictures. Only the words are scrambled:

| Original | Encrypted |
|---|---|
| `Laporan Penjualan Kuartal III` | `Vivwaih Jiuciqxfb Otsrsxc FNH` |
| `Target: 10.000 pengguna` | `Jghmsh: 10.000 ktghnzwo` |

## Features

- **Keeps the file's look**: `.docx`, `.pptx`, `.xlsx` (plus macro/template variants), `.txt`, `.md`, `.csv`, `.tsv`, `.log`. Upper/lower case, spaces, punctuation, numbers, formulas, images and formatting are untouched. Only the letters A–Z change.
- **Decrypt** gives back the original text exactly.
- **Other files** (PDF, images, old `.doc`/`.ppt`, …) can't be scrambled in place. They are encrypted as a whole into `<name.ext> - encrypted.txt`, which decrypts back to the exact original file.
- Modern UI with light and dark themes, drag and drop, and a password confirmation field.
- Picks Encrypt or Decrypt for you, based on the file you choose.
- Never overwrites a file: `report.docx` becomes `report - encrypted.docx`, then `report - decrypted.docx`.

## How it works

This is the original app's algorithm, made reversible and length-preserving:

1. **Hill cipher**: the letters of each piece of text are taken in pairs `(x, y)` and replaced by `K · (x, y) mod 26`, with `K = [[5, 3], [3, 2]]`. If a text has an odd number of letters, the last letter only gets step 2, so the text length never changes.
2. **Password shift**: each letter is shifted by the matching password character (Vigenère style). The position carries on through the whole document, so the same word looks different each time it appears.

Decryption subtracts the shift, then multiplies by `K⁻¹ mod 26 = [[2, 23], [23, 5]]`. Upper/lower case is kept at every position.

For Office files, the app edits only the text elements inside the document's XML (`<w:t>`, `<a:t>`, `<t>`). Styles, field codes, links, numbers and media are copied unchanged. The file's hidden ZIP comment stores a marker and a password check, so the app can tell you when the password is wrong. Plain-text files have no room for such a marker, so decrypting one with the wrong password just gives different gibberish.

> ⚠️ **Don't edit and re-save an encrypted document** before decrypting it. Word or PowerPoint may split or merge the text pieces, and then the text can't be decrypted correctly.
>
> ⚠️ The Hill cipher is a classical cipher. It is great for learning and casual privacy, but for highly sensitive data use modern encryption such as AES. Only the letters A–Z are encrypted. Numbers and accented letters (é, ü) stay readable.

## Installation

```bash
git clone https://github.com/fikrinotes/Encryption-App.git
cd Encryption-App
pip install -r requirements.txt
```

Requires Python 3.8+.

## Usage

```bash
python main.py
```

1. Choose **Encrypt** or **Decrypt**.
2. Drop a file onto the box, or click it to browse.
3. Enter the password. When encrypting, type it twice to confirm it.
4. Click **Encrypt file** or **Decrypt file**.
5. The result is saved next to the original file. Click **Show in folder** to open its location.

| Input | Output |
|---|---|
| `report.docx` | `report - encrypted.docx` |
| `report - encrypted.docx` | `report - decrypted.docx` |
| `photo.pdf` | `photo.pdf - encrypted.txt` (whole-file mode) |

## Tests

```bash
python -m unittest discover tests
```

The Word/PowerPoint/Excel tests also need `pip install python-docx python-pptx openpyxl`. Without them, those tests are skipped.

## Note

Files encrypted by the old version (letters only) cannot be decrypted. That version removed spaces and capital letters, so the original text could not be recovered.
