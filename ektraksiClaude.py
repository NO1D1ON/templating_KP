import os
import json
import base64
from flask import Flask, request, jsonify, render_template_string
from flask_cors import CORS
import google.generativeai as genai
from PIL import Image
from dotenv import load_dotenv
import io

# Load environment variables
load_dotenv()

app = Flask(__name__)
CORS(app)  # Enable CORS for web interface

# Configure Gemini API
GOOGLE_API_KEY = os.getenv('GOOGLE_API_KEY')
if not GOOGLE_API_KEY:
    print("Error: GOOGLE_API_KEY tidak ditemukan. Pastikan file .env sudah benar.")
    exit(1)

genai.configure(api_key=GOOGLE_API_KEY)

class FlexibleDocumentExtractor:
    def __init__(self):
        self.model = genai.GenerativeModel('gemini-1.5-flash-latest')
        
    def format_output(self, raw_response, output_format):
        """Format the response based on requested output format"""
        clean_response = raw_response.strip().replace("```json", "").replace("```", "")
        
        if output_format == "json":
            return clean_response
        elif output_format == "table":
            try:
                # Parse JSON and convert to table format
                data = json.loads(clean_response)
                return self._json_to_table(data)
            except:
                return clean_response
        elif output_format == "text":
            try:
                # Parse JSON and convert to structured text
                data = json.loads(clean_response)
                return self._json_to_text(data)
            except:
                return clean_response
        
        return clean_response
    
    def _json_to_table(self, data, indent=0):
        """Convert JSON to table format"""
        table = ""
        spacing = "  " * indent
        
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, (dict, list)):
                    table += f"{spacing}┌─ {key}:\n"
                    table += self._json_to_table(value, indent + 1)
                else:
                    table += f"{spacing}├─ {key}: {value}\n"
        elif isinstance(data, list):
            for i, item in enumerate(data):
                table += f"{spacing}[{i+1}] "
                if isinstance(item, (dict, list)):
                    table += "\n" + self._json_to_table(item, indent + 1)
                else:
                    table += f"{item}\n"
        
        return table
    
    def _json_to_text(self, data, section_title="HASIL EKSTRAKSI"):
        """Convert JSON to structured text format"""
        text = f"📋 {section_title.upper()}\n"
        text += "=" * 50 + "\n\n"
        
        if isinstance(data, dict):
            for key, value in data.items():
                if isinstance(value, dict):
                    text += f"🏷️  {key.replace('_', ' ').title()}:\n"
                    for sub_key, sub_value in value.items():
                        text += f"   • {sub_key.replace('_', ' ').title()}: {sub_value}\n"
                    text += "\n"
                elif isinstance(value, list):
                    text += f"📝 {key.replace('_', ' ').title()}:\n"
                    for item in value:
                        if isinstance(item, dict):
                            for sub_key, sub_value in item.items():
                                text += f"   • {sub_key.replace('_', ' ').title()}: {sub_value}\n"
                        else:
                            text += f"   • {item}\n"
                    text += "\n"
                else:
                    text += f"📌 {key.replace('_', ' ').title()}: {value}\n"
        
        return text
    
    def extract_from_image(self, image, custom_prompt, output_format="json"):
        """
        Extract data from image using custom prompt
        """
        try:
            # Enhance the prompt with output format instruction
            format_instruction = ""
            if output_format == "json":
                format_instruction = "Sajikan hasil dalam format JSON yang valid dan terstruktur."
            elif output_format == "table":
                format_instruction = "Sajikan hasil dalam format JSON yang nantinya akan dikonversi ke tabel."
            elif output_format == "text":
                format_instruction = "Sajikan hasil dalam format JSON yang nantinya akan dikonversi ke teks terstruktur."
            
            enhanced_prompt = f"""
{custom_prompt}

{format_instruction}

PENTING: 
- Ekstrak hanya informasi yang benar-benar terlihat di gambar
- Jangan membuat asumsi atau menambahkan data yang tidak ada
- Jika informasi tidak tersedia, gunakan "Tidak tersedia" atau null
- Pastikan format output konsisten dan dapat diparse
"""
            
            # Send to Gemini
            response = self.model.generate_content([enhanced_prompt, image])
            
            # Format output
            formatted_result = self.format_output(response.text, output_format)
            
            return {
                'success': True,
                'data': formatted_result,
                'format': output_format
            }
            
        except Exception as e:
            return {
                'success': False,
                'error': str(e),
                'data': None
            }

# Initialize extractor
extractor = FlexibleDocumentExtractor()

@app.route('/')
def index():
    """Serve the web interface"""
    # Read the HTML file content (you would save the HTML artifact as a separate file)
    return render_template_string("""
    <!-- The HTML from the artifact would go here -->
    <!-- For simplicity, I'm showing just the API endpoint -->
    <h1>Flexible Document Extractor API</h1>
    <p>POST to /extract with image and prompt</p>
    """)

@app.route('/extract', methods=['POST'])
def extract_document():
    """API endpoint for document extraction"""
    try:
        # Get form data
        if 'image' not in request.files:
            return jsonify({'success': False, 'error': 'No image file provided'})
        
        image_file = request.files['image']
        custom_prompt = request.form.get('prompt', '')
        output_format = request.form.get('format', 'json')
        
        if not custom_prompt:
            return jsonify({'success': False, 'error': 'No extraction prompt provided'})
        
        # Process image
        image = Image.open(image_file.stream)
        
        # Extract data
        result = extractor.extract_from_image(image, custom_prompt, output_format)
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/extract-base64', methods=['POST'])
def extract_document_base64():
    """API endpoint for document extraction with base64 image"""
    try:
        data = request.get_json()
        
        if not data or 'image' not in data:
            return jsonify({'success': False, 'error': 'No image data provided'})
        
        # Decode base64 image
        image_data = data['image']
        if image_data.startswith('data:image'):
            image_data = image_data.split(',')[1]
        
        image_bytes = base64.b64decode(image_data)
        image = Image.open(io.BytesIO(image_bytes))
        
        custom_prompt = data.get('prompt', '')
        output_format = data.get('format', 'json')
        
        if not custom_prompt:
            return jsonify({'success': False, 'error': 'No extraction prompt provided'})
        
        # Extract data
        result = extractor.extract_from_image(image, custom_prompt, output_format)
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

@app.route('/presets', methods=['GET'])
def get_presets():
    """Get available extraction presets"""
    presets = {
        'invoice': {
            'title': 'Template Invoice',
            'description': 'Ekstrak data dari faktur/invoice',
            'fields': ['nomor_invoice', 'nama_perusahaan', 'tanggal', 'total', 'items']
        },
        'receipt': {
            'title': 'Template Struk',
            'description': 'Ekstrak data dari struk belanja',
            'fields': ['nama_toko', 'tanggal', 'items', 'total', 'pembayaran']
        },
        'id': {
            'title': 'Template KTP/ID',
            'description': 'Ekstrak data dari dokumen identitas',
            'fields': ['nik', 'nama', 'tempat_lahir', 'tanggal_lahir', 'alamat']
        },
        'business_card': {
            'title': 'Template Kartu Nama',
            'description': 'Ekstrak data dari kartu nama',
            'fields': ['nama', 'jabatan', 'perusahaan', 'kontak', 'alamat']
        }
    }
    return jsonify(presets)

# Command line interface (for backward compatibility)
def extract_from_file(image_path, prompt_text, output_format="json"):
    """
    Command line function to extract data from image file
    """
    try:
        print(f"Membaca gambar '{image_path}'...")
        image = Image.open(image_path)
        
        print("Mengirim permintaan ke Gemini... Mohon tunggu.")
        result = extractor.extract_from_image(image, prompt_text, output_format)
        
        if result['success']:
            print("\n--- Hasil Ekstraksi ---")
            print(result['data'])
            print("-----------------------\n")
            return result['data']
        else:
            print(f"Error: {result['error']}")
            return None
            
    except FileNotFoundError:
        print(f"Error: File '{image_path}' tidak ditemukan.")
        return None
    except Exception as e:
        print(f"Terjadi error: {e}")
        return None

if __name__ == "__main__":
    import sys
    
    # Check if running in command line mode
    if len(sys.argv) > 1:
        # Command line mode
        if len(sys.argv) < 3:
            print("Usage: python app.py <image_path> <prompt_text> [output_format]")
            print("Example: python app.py invoice.jpg 'Extract invoice data' json")
            print("Or run without arguments to start web server")
            sys.exit(1)
        
        image_path = sys.argv[1]
        prompt_text = sys.argv[2]
        output_format = sys.argv[3] if len(sys.argv) > 3 else "json"
        
        # Run extraction
        extract_from_file(image_path, prompt_text, output_format)
    else:
        # Web server mode
        print("🚀 Starting Flexible Document Extractor Server...")
        print("📱 Web interface: http://localhost:5000")
        print("🔌 API endpoint: http://localhost:5000/extract")
        print("📋 Presets: http://localhost:5000/presets")
        print("\nPress Ctrl+C to stop the server")
        
        app.run(debug=True, host='0.0.0.0', port=5000)