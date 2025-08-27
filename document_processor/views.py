import os
import json
import io
from django.shortcuts import render
from django.http import JsonResponse, FileResponse
from django.views.decorators.csrf import csrf_exempt
from django.conf import settings # Impor settings Django
from supabase import create_client, Client
from PIL import Image
import google.generativeai as genai
from docx import Document

# --- Konfigurasi dari settings.py ---
# Ambil variabel yang sudah dimuat oleh settings.py
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

# Inisialisasi klien HANYA jika variabelnya ada
try:
    supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
    genai.configure(api_key=GEMINI_API_KEY)
except Exception as e:
    print(f"Peringatan: Gagal menginisialisasi klien. Pastikan variabel .env sudah benar. Error: {e}")


# --- Fungsi Bantuan ---
def get_presets_data():
    return {
        "kop_surat": {
            "title": "Kop Surat Resmi",
            "template_file": "template_kop_surat.docx",
            "fields": "Nomor Surat, Lampiran, Perihal, Tanggal Surat, Nama Penerima, Lokasi Penerima"
        },
        "spt": {
            "title": "Surat Perintah Tugas (SPT)",
            "template_file": "template_spt.docx",
            "fields": "Dasar Surat, Nama Petugas, NIP, Jabatan, Tugas, Lokasi Tugas, Tanggal Pelaksanaan"
        },
    }

# --- Views (Controller) ---
def index(request):
    """Menampilkan halaman utama."""
    return render(request, 'index.html')

def get_presets(request):
    """Menyediakan daftar template."""
    return JsonResponse(get_presets_data())

@csrf_exempt
def generate_document(request):
    """Fungsi utama untuk menangani seluruh alur kerja."""
    if request.method != 'POST':
        return JsonResponse({'error': 'Metode tidak diizinkan'}, status=405)

    try:
        image_file = request.FILES.get('image')
        user_keywords = request.POST.get('prompt')
        template_key = request.POST.get('template_key')

        if not all([image_file, user_keywords, template_key]):
            return JsonResponse({'error': 'Input tidak lengkap'}, status=400)

        # 1. Ekstrak data dengan Gemini
        image = Image.open(image_file)
        model = genai.GenerativeModel('gemini-1.5-flash-latest')
        prompt = f"Anda adalah asisten AI ahli untuk administrasi DLH. Ekstrak informasi berikut: {user_keywords}. Kembalikan dalam format JSON dengan kunci (key) tanpa spasi (gunakan underscore)."
        
        response = model.generate_content([prompt, image])
        # Bersihkan respons sebelum parsing JSON
        cleaned_response_text = response.text.strip().replace("```json", "").replace("```", "")
        extracted_data = json.loads(cleaned_response_text)

        # 2. Buat Dokumen Word dari Template
        presets = get_presets_data()
        template_info = presets.get(template_key)
        if not template_info:
            return JsonResponse({'error': 'Template tidak valid'}, status=400)

        # Ambil template dari Supabase Storage
        template_file_name = template_info['template_file']
        response = supabase.storage.from_('dokumen').download(template_file_name)
        
        doc = Document(io.BytesIO(response))

        for key, value in extracted_data.items():
            placeholder = f"{{{{{key}}}}}"
            for paragraph in doc.paragraphs:
                if placeholder in paragraph.text:
                    paragraph.text = paragraph.text.replace(placeholder, str(value))
        
        # Simpan file ke memory buffer
        file_stream = io.BytesIO()
        doc.save(file_stream)
        file_stream.seek(0)
        
        # 3. Kirim file untuk diunduh
        return FileResponse(file_stream, as_attachment=True, filename=f'{template_key}_generated.docx')

    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)