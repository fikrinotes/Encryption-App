Aplikasi ini adalah aplikasi untuk mengenkripsi dan mendekripsi file apa saja (txt, docx, pptx, xlsx, pdf, gambar, dll.) dengan password, menggunakan Hill Cipher.

Cara menggunakan:
1. Install library: pip install -r requirements.txt
2. Jalankan aplikasi: python main.py
3. Pilih mode Encrypt atau Decrypt.
4. Seret (drag & drop) file ke kotak di aplikasi, atau klik kotak tersebut untuk memilih file.
5. Tuliskan password. Saat enkripsi, ketik password dua kali untuk konfirmasi. Password boleh berisi huruf, angka, spasi, maupun simbol.
6. Klik tombol "Encrypt file" atau "Decrypt file".
7. Hasilnya disimpan di folder yang sama dengan file asli:
   - Enkripsi: laporan.docx  ->  "laporan - encrypted.docx"
   - Dekripsi: "laporan - encrypted.docx"  ->  "laporan - decrypted.docx"
   Klik "Show in folder" untuk membuka lokasinya.

File Word/PowerPoint/Excel/teks yang dienkripsi tetap berbentuk file yang sama dan bisa dibuka seperti biasa. Tata letak, font, warna, tabel, gambar, angka, dan tanda baca tidak berubah, hanya huruf-hurufnya yang diacak. Contoh: "Rencana Proyek 2027" menjadi "Libsgju Wyjdvt 2027".
File lain (PDF, gambar, dll.) dienkripsi utuh menjadi file teks "<nama.ext> - encrypted.txt".
Jangan mengedit lalu menyimpan ulang dokumen terenkripsi sebelum didekripsi, karena teksnya bisa gagal dikembalikan.
Untuk file Office dan file utuh, aplikasi menampilkan pesan error jika password salah.
