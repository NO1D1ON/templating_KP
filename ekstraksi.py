import os
import json
import base64
from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
import google.generativeai as genai
from PIL import Image
from dotenv import load_dotenv
import io

# Muat variabel lingkungan dari file .env
load_dotenv()

# Inisialisasi aplikasi Flask
app = Flask(__name__)
CORS(app)  # Aktifkan CORS untuk antarmuka web

# Konfigurasi Gemini API
GOOGLE_API_KEY = os.getenv('GOOGLE_API_KEY')
if not GOOGLE_API_KEY:
    raise ValueError("Error: GOOGLE_API_KEY tidak ditemukan. Pastikan file .env sudah benar.")
genai.configure(api_key=GOOGLE_API_KEY)

class DocumentExtractorDLH:
    """
    Kelas cerdas untuk ekstraksi dokumen yang disesuaikan untuk
    kebutuhan Dinas Lingkungan Hidup (DLH).
    """
    def __init__(self):
        # Menggunakan model Gemini 1.5 Pro terbaru untuk akurasi maksimal
        self.model = genai.GenerativeModel('gemini-1.5-pro-latest')

    def create_smart_prompt(self, user_keywords):
        """
        Membuat prompt cerdas yang memberikan konteks DLH kepada Gemini,
        bahkan jika input pengguna hanya berupa kata kunci.
        """
        prompt = f"""
        Anda adalah asisten AI ahli untuk administrasi di Dinas Lingkungan Hidup (DLH).
        Tugas Anda adalah mengekstrak informasi dari dokumen resmi dengan presisi tinggi.

        DOKUMEN YANG DIUNGGAH: [Gambar terlampir]

        PERMINTAAN PENGGUNA:
        Ekstrak informasi berikut dari dokumen:
        - {user_keywords.replace(",", "\n- ")}

        INSTRUKSI PENTING:
        1.  **Konteks DLH**: Pahami bahwa dokumen ini berkaitan dengan urusan lingkungan hidup, seperti surat resmi, laporan, pengaduan, atau izin.
        2.  **Akurasi**: Prioritaskan keakuratan data. Jika sebuah informasi tidak ada, tulis "Tidak Ditemukan".
        3.  **Struktur**: Selalu kembalikan hasil dalam format JSON yang valid. Jika ada beberapa data dalam format tabel (misal: daftar nama dalam SPT), kembalikan sebagai array di dalam JSON.
        4.  **Kunci JSON**: Gunakan nama kunci (key) yang bersih dan mudah dipahami, berdasarkan permintaan pengguna.

        Mulai analisis dan berikan hasilnya dalam format JSON.
        """
        return prompt

    def extract_from_image(self, image_object, user_input):
        """
        Fungsi utama untuk mengekstrak data dari objek gambar dan input teks pengguna.
        """
        try:
            # Membuat prompt cerdas dari input pengguna
            prompt = self.create_smart_prompt(user_input)

            # Mengirim permintaan ke Gemini
            response = self.model.generate_content([prompt, image_object])

            # Membersihkan dan mem-parsing respons JSON dari Gemini
            clean_response = response.text.strip().replace("```json", "").replace("```", "")
            
            # Coba parsing JSON, jika gagal kembalikan sebagai teks error
            try:
                parsed_data = json.loads(clean_response)
            except json.JSONDecodeError:
                # Jika Gemini tidak mengembalikan JSON yang valid, berikan pesan error
                return {
                    'success': False,
                    'error': 'Gagal mem-parsing respons dari AI. Coba gunakan permintaan yang lebih spesifik.',
                    'raw_response': clean_response
                }

            return {
                'success': True,
                'data': parsed_data
            }

        except Exception as e:
            return {'success': False, 'error': str(e)}

# Inisialisasi kelas ekstraktor
extractor = DocumentExtractorDLH()

# --- API Endpoints ---
@app.route('/')
def index():
    """Menyajikan antarmuka web sederhana."""
    # Untuk aplikasi nyata, Anda akan menggunakan file HTML terpisah.
    return """
    <h1>API Ekstraktor Dokumen Cerdas - Dinas Lingkungan Hidup</h1>
    <p>Gunakan endpoint <b>/extract</b> dengan metode POST untuk memulai.</p>
    <p>Kunjungi <b>/presets</b> untuk melihat template yang tersedia.</p>
    """

@app.route('/presets', methods=['GET'])
def get_presets():
    """Menyediakan template kustom untuk kebutuhan Dinas Lingkungan Hidup."""
    presets_dlh = {
        "kop_surat": {
            "title": "Kop Surat Resmi",
            "description": "Ekstrak informasi standar dari kepala surat dinas.",
            "fields": "Nama Instansi, Alamat Lengkap, Nomor Telepon, Email, Website, Nomor Surat, Lampiran, Perihal, Tanggal Surat"
        },
        "pengaduan": {
            "title": "Laporan Pengaduan Masyarakat",
            "description": "Ekstrak detail dari formulir atau surat pengaduan.",
            "fields": "Nama Pelapor, NIK, Alamat Pelapor, Nomor Telepon Pelapor, Lokasi Kejadian, Uraian Pengaduan, Tanggal Laporan"
        },
        "spt": {
            "title": "Surat Perintah Tugas (SPT)",
            "description": "Ekstrak informasi dari Surat Perintah Tugas.",
            "fields": "Dasar Surat, Nama Petugas (semua), NIP/Pangkat (semua), Jabatan (semua), Tugas yang dilaksanakan, Lokasi Tugas, Tanggal Pelaksanaan, Pejabat yang memberi perintah"
        },
        "berita_acara": {
            "title": "Berita Acara",
            "description": "Ekstrak poin-poin penting dari Berita Acara (misal: BAST, Pemeriksaan).",
            "fields": "Jenis Berita Acara, Nomor, Tanggal, Pihak Pertama (Nama/Jabatan), Pihak Kedua (Nama/Jabatan), Isi Pokok Berita Acara, Daftar Saksi"
        },
        "amdal": {
            "title": "Dokumen AMDAL",
            "description": "Ekstrak data kunci dari ringkasan eksekutif atau halaman depan AMDAL.",
            "fields": "Nama Proyek/Kegiatan, Pemrakarsa, Lokasi Proyek, Nomor Dokumen, Tanggal Dokumen, Ringkasan Dampak Penting, Rekomendasi"
        }
    }
    return jsonify(presets_dlh)

@app.route('/extract', methods=['POST'])
def handle_extraction():
    """Endpoint utama untuk menerima file gambar dan permintaan ekstraksi."""
    if 'image' not in request.files:
        return jsonify({'success': False, 'error': 'File gambar tidak ditemukan'}), 400

    image_file = request.files['image']
    user_input = request.form.get('prompt', '')

    if not user_input:
        return jsonify({'success': False, 'error': 'Teks permintaan (kata kunci) tidak boleh kosong'}), 400

    try:
        image_object = Image.open(image_file.stream)
        result = extractor.extract_from_image(image_object, user_input)
        return jsonify(result)
    except Exception as e:
        return jsonify({'success': False, 'error': f"Gagal memproses gambar: {e}"}), 500

# --- Menjalankan Aplikasi ---
if __name__ == "__main__":
    print("🚀 Memulai Server Ekstraktor Dokumen DLH...")
    print("🌐 Buka di browser: http://127.0.0.1:5000")
    print("📚 Cek template di: http://127.0.0.1:5000/presets")
    app.run(debug=True, host='0.0.0.0', port=5000)