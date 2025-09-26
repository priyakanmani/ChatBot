



# """
# Enhanced Campus Assistant Bot with Language-Agnostic Support
# - Automatically detects user language and responds in the same language
# - Supports multiple Indian languages
# - Maintains context and language consistency throughout the conversation
# - Passes general questions to Gemini API when no local results are found
# """

# import os
# import sys
# import json
# import argparse
# import re
# import logging
# from datetime import datetime, timedelta, timezone
# from typing import List, Tuple, Dict, Any, Optional

# # --- Calendar data import ---
# try:
#     from calendar_data import CALENDAR_DATA
# except ImportError:
#     print("Warning: calendar_data.py not found. Using empty calendar data.")
#     CALENDAR_DATA = {}

# # --- NLP / embeddings / search ---
# import numpy as np
# from sentence_transformers import SentenceTransformer
# import faiss

# # --- file parsing ---
# import pdfplumber
# from docx import Document

# # --- translation & lang detect ---
# from langdetect import detect, DetectorFactory
# from deep_translator import GoogleTranslator
# DetectorFactory.seed = 0

# # --- web server ---
# from fastapi import FastAPI, HTTPException
# from fastapi.middleware.cors import CORSMiddleware
# from pydantic import BaseModel
# import uvicorn

# # --- Gemini API ---
# import google.generativeai as genai

# # Configure logging
# logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
# logger = logging.getLogger(__name__)

# # Configure Gemini
# genai.configure(api_key="AIzaSyBmqsP3XK7ti-HjBKpbw5YqddgKuuSJF2U")
# gemini_model = genai.GenerativeModel("gemini-1.5-flash")

# # --- constants ---
# DOCS_DIR = "docs"
# INDEX_PATH = "faiss.index"
# META_PATH = "meta.json"
# EMB_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
# TOP_K = 5
# SCORE_THRESHOLD = 0.25
# LOG_FILE = "chat_logs.json"

# # global placeholders
# embedder = None
# faiss_index = None
# meta_list = None
# session_history = {}
# calendar_obj = None

# # --- HOD JSON Data ---
# HOD_DATA = {
#   "total": 11,
#   "hods": [
#     {"department": "Civil Engineering", "hod_name": "Dr. S. Balaji", "email": "balaji.civil@kongu.ac.in", "contact": "9876543210"},
#     {"department": "Mechanical Engineering", "hod_name": "Dr. P. Selvakumar", "email": "selvakumar.mech@kongu.ac.in", "contact": "9876543211"},
#     {"department": "Mechatronics Engineering", "hod_name": "Dr. B. Meenakshi Priya", "email": "meenakshi.mechatronics@kongu.ac.in", "contact": "9876543212"},
#     {"department": "Automobile Engineering", "hod_name": "Dr. P. C. Murugan", "email": "murugan.auto@kongu.ac.in", "contact": "9876543213"},
#     {"department": "Electronics and Communication Engineering", "hod_name": "Dr. N. Kasthuri", "email": "kasthuri.ece@kongu.ac.in", "contact": "9876543214"},
#     {"department": "Electrical and Electronics Engineering", "hod_name": "Dr. M. Karthik", "email": "karthik.eee@kongu.ac.in", "contact": "9876543215"},
#     {"department": "Electronics and Instrumentation Engineering", "hod_name": "Dr. S. Suji Prasad", "email": "suji.eie@kongu.ac.in", "contact": "9876543216"},
#     {"department": "Computer Science and Engineering", "hod_name": "Dr. S. Malliga", "email": "malliga.cse@kongu.ac.in", "contact": "9876543217"},
#     {"department": "Information Technology", "hod_name": "Dr. S. Anandamurugan", "email": "anandamurugan.it@kongu.ac.in", "contact": "9876543218"},
#     {"department": "Artificial Intelligence", "hod_name": "Dr. R. R. Rajalaxmi", "email": "rajalaxmi.ai@kongu.ac.in", "contact": "9876543219"}
#   ]
# }

# # Department alias map
# DEPT_ALIASES = {
#     "cse": "Computer Science and Engineering",
#     "computer science": "Computer Science and Engineering",
#     "it": "Information Technology",
#     "information tech": "Information Technology",
#     "mech": "Mechanical Engineering",
#     "mechanical": "Mechanical Engineering",
#     "civil": "Civil Engineering",
#     "eee": "Electrical and Electronics Engineering",
#     "ece": "Electronics and Communication Engineering",
#     "eie": "Electronics and Instrumentation Engineering",
#     "csd": "Computer Science and Design",
#     "chemical": "Chemical Engineering",
#     "food tech": "Food Technology",
#     "mechatronics": "Mechatronics Engineering",
#     "automile": "Automobile Engineering",
#     "ai": "Artificial Intelligence",
#     "artificial intelligence": "Artificial Intelligence"
# }

# # Language mapping
# LANGUAGE_MAP = {
#     "en": "English",
#     "ta": "Tamil",
#     "hi": "Hindi",
#     "te": "Telugu",
#     "ml": "Malayalam",
#     "kn": "Kannada"
# }

# # --- Data Models ---
# class ChatRequest(BaseModel):
#     session_id: str
#     message: str
#     language: str = "auto"

# # --- Calendar System ---
# class CollegeCalendar:
#     def __init__(self, calendar_data: Dict[str, Dict[str, str]]):
#         self.calendar = calendar_data
#         self.date_format = "%Y-%m-%d"
    
#     def is_working_day(self, date_str: str) -> Tuple[bool, str]:
#         date_entry = self.calendar.get(date_str)
#         if not date_entry:
#             return (False, "Date not found in calendar")
#         return (date_entry["type"] == "Working", date_entry["reason"])
    
#     def get_upcoming_holidays(self, days_ahead: int = 30) -> List[Dict[str, str]]:
#         today = datetime.now().date()
#         end_date = today + timedelta(days=days_ahead)
#         upcoming_holidays = []
        
#         for date_str, info in self.calendar.items():
#             try:
#                 date_obj = datetime.strptime(date_str, self.date_format).date()
#                 if today <= date_obj <= end_date and info["type"] == "Holiday":
#                     upcoming_holidays.append({
#                         "date": date_str,
#                         "day": info["day"],
#                         "reason": info["reason"]
#                     })
#             except ValueError:
#                 continue
        
#         upcoming_holidays.sort(key=lambda x: x["date"])
#         return upcoming_holidays
    
#     def find_long_weekends(self, days_ahead: int = 90) -> List[Dict[str, Any]]:
#         today = datetime.now().date()
#         end_date = today + timedelta(days=days_ahead)
#         date_entries = []
        
#         for date_str, info in self.calendar.items():
#             try:
#                 date_obj = datetime.strptime(date_str, self.date_format).date()
#                 if today <= date_obj <= end_date:
#                     date_entries.append((date_obj, info))
#             except ValueError:
#                 continue
        
#         date_entries.sort(key=lambda x: x[0])
#         long_weekends = []
#         current_streak = []
        
#         for date_obj, info in date_entries:
#             if info["type"] == "Holiday":
#                 if not current_streak or (date_obj - current_streak[-1][0]).days == 1:
#                     current_streak.append((date_obj, info))
#                 else:
#                     if len(current_streak) >= 3:
#                         long_weekends.append(self._format_long_weekend(current_streak))
#                     current_streak = [(date_obj, info)]
#             else:
#                 if current_streak and len(current_streak) >= 3:
#                     long_weekends.append(self._format_long_weekend(current_streak))
#                 current_streak = []
        
#         if current_streak and len(current_streak) >= 3:
#             long_weekends.append(self._format_long_weekend(current_streak))
        
#         return long_weekends
    
#     def _format_long_weekend(self, streak: List[Tuple[datetime.date, Dict[str, str]]]) -> Dict[str, Any]:
#         start_date = streak[0][0]
#         end_date = streak[-1][0]
#         reasons = [info["reason"] for _, info in streak]
        
#         return {
#             "start_date": start_date.strftime(self.date_format),
#             "end_date": end_date.strftime(self.date_format),
#             "duration_days": len(streak),
#             "reasons": reasons,
#             "days": [date.strftime("%A") for date, _ in streak]
#         }
    
#     def get_date_info(self, date_str: str) -> Dict[str, Any]:
#         if date_str in self.calendar:
#             info = self.calendar[date_str].copy()
#             info["is_working"] = info["type"] == "Working"
#             return info
        
#         try:
#             date_obj = datetime.strptime(date_str, self.date_format)
#             day_of_week = date_obj.strftime("%A")
            
#             if day_of_week in ["Saturday", "Sunday"]:
#                 return {
#                     "day": day_of_week,
#                     "type": "Holiday",
#                     "reason": "Weekly Holiday",
#                     "is_working": False,
#                     "note": "Inferred from day of week"
#                 }
#             else:
#                 return {
#                     "day": day_of_week,
#                     "type": "Working",
#                     "reason": "Normal Working Day",
#                     "is_working": True,
#                     "note": "Inferred from day of week"
#                 }
#         except ValueError:
#             return {"error": "Invalid date format. Use YYYY-MM-DD"}

# # --- Enhanced Utility Functions ---
# def chunk_text_semantic(text: str, max_chars: int = 1000, overlap: int = 200) -> List[str]:
#     """Enhanced chunking that respects sentence boundaries"""
#     sentences = re.split(r'(?<=[.!?])\s+', text)
#     chunks = []
#     current_chunk = []
#     current_length = 0
    
#     for sentence in sentences:
#         sentence_length = len(sentence)
#         if current_length + sentence_length <= max_chars:
#             current_chunk.append(sentence)
#             current_length += sentence_length + 1
#         else:
#             if current_chunk:
#                 chunks.append(" ".join(current_chunk))
#             current_chunk = [sentence]
#             current_length = sentence_length
    
#     if current_chunk:
#         chunks.append(" ".join(current_chunk))
    
#     return chunks

# def get_hod_from_message(message: str) -> str:
#     msg_lower = message.lower()

#     for alias, dept in DEPT_ALIASES.items():
#         if alias in msg_lower:
#             for hod in HOD_DATA["hods"]:
#                 if hod["department"].lower() == dept.lower():
#                     return f"HOD of {hod['department']} is {hod['hod_name']}. Email: {hod['email']}, Contact: {hod['contact']}"

#     for hod in HOD_DATA["hods"]:
#         if hod["department"].lower() in msg_lower:
#             return f"HOD of {hod['department']} is {hod['hod_name']}. Email: {hod['email']}, Contact: {hod['contact']}"

#     return "Sorry, I could not find the HOD details for that department."

# def extract_text_from_pdf(path: str) -> str:
#     text = []
#     try:
#         with pdfplumber.open(path) as pdf:
#             for page in pdf.pages:
#                 txt = page.extract_text()
#                 if txt:
#                     text.append(txt)
#     except Exception as e:
#         logger.error(f"PDF read error: {path}, {e}")
#     return "\n".join(text)

# def extract_text_from_docx(path: str) -> str:
#     try:
#         doc = Document(path)
#         return "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
#     except Exception as e:
#         logger.error(f"DOCX read error: {path}, {e}")
#         return ""

# def extract_text_from_ppt(path: str) -> str:
#     try:
#         import zipfile
#         text = []
#         with zipfile.ZipFile(path, 'r') as pptx:
#             slide_files = [f for f in pptx.namelist() if f.startswith('ppt/slides/slide')]
#             for slide_file in slide_files:
#                 try:
#                     with pptx.open(slide_file) as slide:
#                         content = slide.read().decode('utf-8', errors='ignore')
#                         text_matches = re.findall(r'<a:t[^>]*>(.*?)</a:t>', content)
#                         text.extend(text_matches)
#                 except:
#                     continue
#         return "\n".join(text) if text else ""
#     except Exception as e:
#         logger.error(f"PPT read error: {path}, {e}")
#         return ""

# def read_text_file(path: str) -> str:
#     try:
#         with open(path, "r", encoding="utf-8", errors='ignore') as f:
#             return f.read()
#     except Exception as e:
#         logger.error(f"TXT read error: {path}, {e}")
#         return ""

# def create_advanced_index(embeddings: np.ndarray, index_path: str = INDEX_PATH):
#     """Create HNSW index for better performance"""
#     d = embeddings.shape[1]
#     index = faiss.IndexHNSWFlat(d, 32)
#     index.hnsw.efConstruction = 200
#     faiss.normalize_L2(embeddings)
#     index.add(embeddings)
#     faiss.write_index(index, index_path)
#     return index

# def build_index(docs_folder: str = DOCS_DIR, index_path: str = INDEX_PATH, meta_path: str = META_PATH):
#     global embedder
#     os.makedirs(docs_folder, exist_ok=True)
#     embedder = SentenceTransformer(EMB_MODEL)
#     embeddings = []
#     metas = []
    
#     files = [f for f in os.listdir(docs_folder) if os.path.isfile(os.path.join(docs_folder, f))]
    
#     if not files:
#         logger.warning(f"No files found in '{docs_folder}'")
#         return
    
#     for fname in sorted(files):
#         path = os.path.join(docs_folder, fname)
#         lower = fname.lower()
#         text = ""
        
#         if lower.endswith(".pdf"):
#             text = extract_text_from_pdf(path)
#         elif lower.endswith((".doc", ".docx")):
#             text = extract_text_from_docx(path)
#         elif lower.endswith((".ppt", ".pptx")):
#             text = extract_text_from_ppt(path)
#         elif lower.endswith((".txt", ".md", ".rtf")):
#             text = read_text_file(path)
#         else:
#             logger.info(f"Skipping unknown file type: {fname}")
#             continue
        
#         if not text.strip():
#             logger.info(f"Skipping empty file: {fname}")
#             continue
        
#         chunks = chunk_text_semantic(text)
#         for i, chunk in enumerate(chunks):
#             emb = embedder.encode(chunk, convert_to_numpy=True).astype("float32")
#             embeddings.append(emb)
#             metas.append({"source": fname, "chunk_id": i, "text": chunk[:4000]})
        
#         logger.info(f"Processed {fname}: {len(chunks)} chunks")
    
#     if not embeddings:
#         logger.warning("No documents processed.")
#         return
    
#     X = np.vstack(embeddings)
#     create_advanced_index(X, index_path)
    
#     with open(meta_path, "w", encoding="utf-8") as f:
#         json.dump(metas, f, ensure_ascii=False, indent=2)
    
#     logger.info(f"Index built -> {index_path}, meta -> {meta_path} with {len(metas)} chunks.")

# def load_index(index_path: str = INDEX_PATH, meta_path: str = META_PATH):
#     global embedder, faiss_index, meta_list
#     if embedder is None:
#         embedder = SentenceTransformer(EMB_MODEL)
    
#     if not os.path.exists(index_path) or not os.path.exists(meta_path):
#         raise FileNotFoundError("Index or meta file not found. Run ingest first.")
    
#     faiss_index = faiss.read_index(index_path)
#     with open(meta_path, "r", encoding="utf-8") as f:
#         meta_list = json.load(f)
#     logger.info(f"Index and metadata loaded. chunks: {len(meta_list)}")

# def detect_lang(text: str) -> str:
#     try:
#         lang = detect(text)
#         # Map similar languages to supported ones
#         if lang in LANGUAGE_MAP:
#             return lang
#         # Handle similar language codes
#         if lang.startswith('zh'):
#             return 'en'  # Default to English for Chinese
#         if lang in ['mr', 'bn', 'gu', 'pa', 'ur']:
#             return 'hi'  # Map related Indian languages to Hindi
#         return 'en'  # Default to English
#     except:
#         return "en"

# def translate_text(text: str, src: str = "auto", tgt: str = "en") -> str:
#     if not text or src == tgt:
#         return text
#     try:
#         return GoogleTranslator(source=src, target=tgt).translate(text)
#     except Exception as e:
#         logger.error(f"Translation error: {e}")
#         return text

# def translate_response(response: str, target_lang: str) -> str:
#     if target_lang == "en" or not response.strip():
#         return response
#     try:
#         return GoogleTranslator(source="auto", target=target_lang).translate(response)
#     except Exception as e:
#         logger.error(f"Translation error: {e}")
#         return response

# def query_index(question_en: str, top_k: int = TOP_K) -> List[Tuple[dict, float]]:
#     global embedder, faiss_index, meta_list
#     if embedder is None or faiss_index is None or meta_list is None:
#         return []
    
#     q = embedder.encode(question_en, convert_to_numpy=True).astype("float32")
#     q = q.reshape(1, -1)
#     faiss.normalize_L2(q)
#     D, I = faiss_index.search(q, top_k)
    
#     results = []
#     for score, idx in zip(D[0], I[0]):
#         if idx >= 0 and idx < len(meta_list):
#             meta = meta_list[idx]
#             results.append((meta, float(score)))
    
#     return results

# def is_hod_query(message: str) -> bool:
#     """Check if the message is specifically about HOD information"""
#     hod_keywords = ['hod', 'head of department', 'department head', 'contact hod', 'who is hod', 'hod of']
#     message_lower = message.lower()
    
#     # Check for HOD keywords
#     has_hod_keyword = any(keyword in message_lower for keyword in hod_keywords)
    
#     # Check for department names
#     has_department = any(dept.lower() in message_lower for dept in DEPT_ALIASES.keys()) or \
#                     any(dept.lower() in message_lower for dept in [hod['department'].lower() for hod in HOD_DATA['hods']])
    
#     return has_hod_keyword and has_department

# def is_calendar_query(message: str) -> bool:
#     """Check if the message is specifically about calendar information"""
#     calendar_keywords = [
#         'calendar', 'holiday', 'working day', 'vacation', 'schedule', 'date',
#         'long weekend', 'upcoming holiday', 'next holiday', 'is today holiday',
#         'is tomorrow holiday', 'working days', 'holidays list'
#     ]
    
#     date_patterns = [
#         r'\d{4}-\d{2}-\d{2}',  # YYYY-MM-DD
#         r'\d{1,2}/\d{1,2}/\d{4}',  # MM/DD/YYYY
#         r'\d{1,2}-\d{1,2}-\d{4}',  # MM-DD-YYYY
#         r'today', 'tomorrow', 'next week', 'next month'
#     ]
    
#     message_lower = message.lower()
    
#     # Check for calendar keywords
#     has_calendar_keyword = any(keyword in message_lower for keyword in calendar_keywords)
    
#     # Check for date patterns
#     has_date_pattern = any(re.search(pattern, message_lower) for pattern in date_patterns)
    
#     return has_calendar_keyword or has_date_pattern

# def get_gemini_response_direct(question: str, target_lang: str) -> str:
#     """Get response directly from Gemini API without any local context"""
#     try:
#         language_name = LANGUAGE_MAP.get(target_lang, "English")
#         prompt = f"""
#         You are a helpful campus assistant for Kongu Engineering College. 
#         Please answer the following question in {language_name} in a helpful and informative manner.
        
#         QUESTION: {question}
        
#         Please provide a comprehensive and accurate response in {language_name}.
#         If you don't have specific information, be honest about it but still try to be helpful.
#         """
        
#         response = gemini_model.generate_content(prompt)
#         return response.text
#     except Exception as e:
#         logger.error(f"Gemini direct response error: {e}")
#         fallback = "I apologize, but I'm having trouble generating a response at the moment. Please try again later."
#         return translate_response(fallback, target_lang)

# def refine_with_gemini(question: str, context: str, target_lang: str, previous_results: List[str] = None) -> str:
#     """Use Gemini to refine and enhance the response in the target language"""
#     language_name = LANGUAGE_MAP.get(target_lang, "English")
    
#     prompt = f"""
#     Based on the following context from college documents, provide a comprehensive and well-structured answer to the question.
#     Please respond in {language_name}.

#     QUESTION: {question}

#     CONTEXT FROM DOCUMENTS:
#     {context}

#     {"PREVIOUS SEARCH RESULTS: " + ' | '.join(previous_results) if previous_results else ""}

#     Please provide:
#     1. A clear, direct answer to the question in {language_name}
#     2. Additional relevant information from the context
#     3. Proper formatting with bullet points or numbered lists where appropriate
#     4. Source attribution if available

#     Answer in a professional and informative tone in {language_name}.
#     """
    
#     try:
#         response = gemini_model.generate_content(prompt)
#         return response.text
#     except Exception as e:
#         logger.error(f"Gemini refinement error: {e}")
#         # Fallback to simple translation
#         fallback_response = f"I found this information:\n\n{context}\n\nSource: Document"
#         return translate_response(fallback_response, target_lang)

# def append_log(session_id: str, user: str, bot: str, sources: list, language: str):
#     entry = {
#         "session_id": session_id,
#         "user": user,
#         "bot": bot,
#         "sources": sources,
#         "language": language,
#         "time": datetime.now(timezone.utc).isoformat()
#     }
    
#     logs = []
#     if os.path.exists(LOG_FILE):
#         try:
#             with open(LOG_FILE, "r", encoding="utf-8") as f:
#                 logs = json.load(f)
#         except:
#             logs = []
    
#     logs.append(entry)
#     with open(LOG_FILE, "w", encoding="utf-8") as f:
#         json.dump(logs, f, ensure_ascii=False, indent=2)

# def process_calendar_query(message: str, calendar: CollegeCalendar, target_lang: str) -> str:
#     message_lower = message.lower()
    
#     date_pattern = r'(\d{4}-\d{2}-\d{2})'
#     date_matches = re.findall(date_pattern, message)
    
#     if date_matches:
#         date_str = date_matches[0]
#         info = calendar.get_date_info(date_str)
#         if "error" in info:
#             return f"Error: {info['error']}"
        
#         status = "Working Day" if info["is_working"] else "Holiday"
#         response = f"On {date_str} ({info['day']}): {status}\nReason: {info['reason']}"
#         return translate_response(response, target_lang)
    
#     if "upcoming holiday" in message_lower or "next holiday" in message_lower:
#         holidays = calendar.get_upcoming_holidays(30)
#         if not holidays:
#             return translate_response("No upcoming holidays in the next 30 days.", target_lang)
        
#         response = "📅 Upcoming Holidays:\n\n"
#         for holiday in holidays[:5]:
#             response += f"• {holiday['date']} ({holiday['day']}): {holiday['reason']}\n"
#         return translate_response(response, target_lang)
    
#     if "long weekend" in message_lower:
#         long_weekends = calendar.find_long_weekends(180)
#         if not long_weekends:
#             return translate_response("No long weekends (3+ days) in the next 6 months.", target_lang)
        
#         response = "🏖️ Long Weekends:\n\n"
#         for lw in long_weekends:
#             response += f"• {lw['start_date']} to {lw['end_date']} ({lw['duration_days']} days): {', '.join(lw['reasons'])}\n"
#         return translate_response(response, target_lang)
    
#     if "calendar" in message_lower or "holiday" in message_lower:
#         response = "I can help with calendar queries. Ask me about:\n• Specific dates (e.g., '2025-08-15')\n• Upcoming holidays\n• Long weekends\n• Working day status"
#         return translate_response(response, target_lang)
    
#     return translate_response("I'm not sure what calendar information you're looking for.", target_lang)

# # --- FastAPI app ---
# app = FastAPI(title="Enhanced Campus Multilingual Chatbot")

# app.add_middleware(
#     CORSMiddleware,
#     allow_origins=["*"],
#     allow_credentials=True,
#     allow_methods=["*"],
#     allow_headers=["*"],
# )

# @app.post("/chat")
# def chat_endpoint(req: ChatRequest):
#     global faiss_index, meta_list, calendar_obj
    
#     if faiss_index is None or meta_list is None:
#         raise HTTPException(status_code=503, detail="Index not loaded. Please run ingest first.")
    
#     session_id = req.session_id.strip()
#     message = req.message.strip()
#     requested_language = req.language.strip().lower()
    
#     if not message:
#         return {"reply": "Please provide a message.", "escalated": False, "language": "en"}
    
#     # Detect user language if auto mode is selected
#     if requested_language == "auto":
#         detected_lang = detect_lang(message)
#     else:
#         detected_lang = requested_language
    
#     # Store language preference in session
#     if session_id not in session_history:
#         session_history[session_id] = {"language": detected_lang, "messages": []}
#     else:
#         session_history[session_id]["language"] = detected_lang
    
#     # Translate message to English for processing if needed
#     if detected_lang != "en":
#         message_en = translate_text(message, src=detected_lang, tgt="en")
#     else:
#         message_en = message

#     # Initialize calendar
#     if calendar_obj is None:
#         calendar_obj = CollegeCalendar(CALENDAR_DATA)
    
#     # --- HOD queries ---
#     if is_hod_query(message_en):
#         if "all" in message_en.lower():
#             reply = json.dumps(HOD_DATA, indent=2)
#         else:
#             reply = get_hod_from_message(message_en)
        
#         # Translate response to detected language
#         reply_translated = translate_response(reply, detected_lang)
#         append_log(session_id, message, reply_translated, [{"source": "HOD_JSON"}], detected_lang)
#         session_history[session_id]["messages"].append({"user": message, "bot": reply_translated})
#         return {"reply": reply_translated, "escalated": False, "sources": [{"source": "HOD_JSON"}], "language": detected_lang}
    
#     # --- Calendar queries ---
#     if is_calendar_query(message_en):
#         reply = process_calendar_query(message_en, calendar_obj, detected_lang)
#         sources_info = [{"source": "College Calendar"}]
#         append_log(session_id, message, reply, sources_info, detected_lang)
#         session_history[session_id]["messages"].append({"user": message, "bot": reply})
#         return {"reply": reply, "escalated": False, "sources": sources_info, "language": detected_lang}
    
#     # --- Document search ---
#     results = query_index(message_en, top_k=TOP_K)
#     top_score = results[0][1] if results else 0.0
#     has_good_local_results = top_score >= SCORE_THRESHOLD

#     if has_good_local_results:
#         # Combine top results for context
#         context = "\n\n".join([f"Source: {meta['source']}\n{meta['text']}" for meta, score in results[:3]])
#         previous_results = [meta['text'][:200] for meta, score in results[:3]]
        
#         # Refine with Gemini in the target language
#         refined_reply = refine_with_gemini(message_en, context, detected_lang, previous_results)
        
#         sources_info = [{"source": meta["source"], "score": score} for meta, score in results[:3]]
        
#         append_log(session_id, message, refined_reply, sources_info, detected_lang)
#         session_history[session_id]["messages"].append({"user": message, "bot": refined_reply})
        
#         return {
#             "reply": refined_reply,
#             "escalated": False,
#             "sources": sources_info,
#             "language": detected_lang
#         }
#     else:
#         # --- Direct Gemini API response for everything else ---
#         gemini_reply = get_gemini_response_direct(message_en, detected_lang)
#         sources_info = [{"source": "Gemini API", "score": 1.0}]
        
#         append_log(session_id, message, gemini_reply, sources_info, detected_lang)
#         session_history[session_id]["messages"].append({"user": message, "bot": gemini_reply})
        
#         return {
#             "reply": gemini_reply,
#             "escalated": True,  # Mark as escalated since it's using external API
#             "sources": sources_info,
#             "language": detected_lang
#         }

# @app.get("/history/{session_id}")
# def get_history(session_id: str):
#     if session_id in session_history:
#         return {"session_id": session_id, "history": session_history[session_id]["messages"], "language": session_history[session_id]["language"]}
#     return {"session_id": session_id, "history": [], "language": "en"}

# @app.post("/ingest")
# def ingest_endpoint():
#     try:
#         build_index()
#         load_index()
#         return {"status": "ingest completed successfully", "chunks": len(meta_list) if meta_list else 0}
#     except Exception as e:
#         raise HTTPException(status_code=500, detail=f"Ingest failed: {str(e)}")

# @app.get("/health")
# def health_check():
#     return {
#         "status": "healthy" if faiss_index is not None and meta_list is not None else "index_not_loaded",
#         "chunks_loaded": len(meta_list) if meta_list else 0,
#         "index_loaded": faiss_index is not None,
#         "calendar_loaded": calendar_obj is not None
#     }

# @app.get("/stats")
# def get_stats():
#     return {
#         "total_sessions": len(session_history),
#         "total_chunks": len(meta_list) if meta_list else 0,
#         "index_type": "HNSW" if faiss_index else "None",
#         "supported_languages": list(LANGUAGE_MAP.keys())
#     }

# @app.get("/languages")
# def get_supported_languages():
#     return {"languages": LANGUAGE_MAP}

# def main():
#     parser = argparse.ArgumentParser(description="Enhanced Campus Chatbot with Document Search and Gemini Fallback")
#     parser.add_argument("cmd", choices=["ingest", "serve"], help="ingest -> build index; serve -> start API")
#     parser.add_argument("--host", default="0.0.0.0", help="Server host address")
#     parser.add_argument("--port", type=int, default=8000, help="Server port")
#     parser.add_argument("--reload", action="store_true", help="Enable hot reload (development)")
    
#     args = parser.parse_args()

#     if args.cmd == "ingest":
#         print("Starting document ingestion...")
#         build_index()
#         print("Ingest completed successfully!")
#         print("You can now run 'python bot.py serve' to start the server")
        
#     elif args.cmd == "serve":
#         try:
#             load_index()
#             print(f"🚀 Server starting on http://{args.host}:{args.port}")
#             print("📊 Health check: /health")
#             print("📈 Statistics: /stats")
#             print("🌐 Supported languages: /languages")
#             print("💬 Chat endpoint: POST /chat")
#             print("📖 History: GET /history/{session_id}")
#             print("📥 Ingest: POST /ingest")
            
#             uvicorn.run(
#                 app, 
#                 host=args.host, 
#                 port=args.port, 
#                 reload=args.reload,
#                 log_level="info"
#             )
#         except Exception as e:
#             logger.error(f"Failed to start server: {e}")
#             sys.exit(1)

# if __name__ == "__main__":
#     main()





"""
Enhanced Campus Assistant Bot with Language-Agnostic Support
- Automatically detects user language and responds in the same language
- Supports multiple Indian languages
- Maintains context and language consistency throughout the conversation
- Passes general questions to Gemini API when appropriate
"""

import os
import sys
import json
import argparse
import re
import logging
from datetime import datetime, timedelta, timezone
from typing import List, Tuple, Dict, Any, Optional

# --- Calendar data import ---
try:
    from calendar_data import CALENDAR_DATA
except ImportError:
    print("Warning: calendar_data.py not found. Using empty calendar data.")
    CALENDAR_DATA = {}

# --- NLP / embeddings / search ---
import numpy as np
from sentence_transformers import SentenceTransformer
import faiss

# --- file parsing ---
import pdfplumber
from docx import Document

# --- translation & lang detect ---
from langdetect import detect, DetectorFactory
from deep_translator import GoogleTranslator
DetectorFactory.seed = 0

# --- web server ---
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

# --- Gemini API ---
import google.generativeai as genai

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Configure Gemini
genai.configure(api_key="AIzaSyBmqsP3XK7ti-HjBKpbw5YqddgKuuSJF2U")
gemini_model = genai.GenerativeModel("gemini-1.5-flash")

# --- constants ---
DOCS_DIR = "docs"
INDEX_PATH = "faiss.index"
META_PATH = "meta.json"
EMB_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
TOP_K = 5
SCORE_THRESHOLD = 0.25
LOG_FILE = "chat_logs.json"

# global placeholders
embedder = None
faiss_index = None
meta_list = None
session_history = {}
calendar_obj = None

# --- HOD JSON Data ---
HOD_DATA = {
  "total": 11,
  "hods": [
    {"department": "Civil Engineering", "hod_name": "Dr. S. Balaji", "email": "balaji.civil@kongu.ac.in", "contact": "9876543210"},
    {"department": "Mechanical Engineering", "hod_name": "Dr. P. Selvakumar", "email": "selvakumar.mech@kongu.ac.in", "contact": "9876543211"},
    {"department": "Mechatronics Engineering", "hod_name": "Dr. B. Meenakshi Priya", "email": "meenakshi.mechatronics@kongu.ac.in", "contact": "9876543212"},
    {"department": "Automobile Engineering", "hod_name": "Dr. P. C. Murugan", "email": "murugan.auto@kongu.ac.in", "contact": "9876543213"},
    {"department": "Electronics and Communication Engineering", "hod_name": "Dr. N. Kasthuri", "email": "kasthuri.ece@kongu.ac.in", "contact": "9876543214"},
    {"department": "Electrical and Electronics Engineering", "hod_name": "Dr. M. Karthik", "email": "karthik.eee@kongu.ac.in", "contact": "9876543215"},
    {"department": "Electronics and Instrumentation Engineering", "hod_name": "Dr. S. Suji Prasad", "email": "suji.eie@kongu.ac.in", "contact": "9876543216"},
    {"department": "Computer Science and Engineering", "hod_name": "Dr. S. Malliga", "email": "malliga.cse@kongu.ac.in", "contact": "9876543217"},
    {"department": "Information Technology", "hod_name": "Dr. S. Anandamurugan", "email": "anandamurugan.it@kongu.ac.in", "contact": "9876543218"},
    {"department": "Artificial Intelligence", "hod_name": "Dr. R. R. Rajalaxmi", "email": "rajalaxmi.ai@kongu.ac.in", "contact": "9876543219"}
  ]
}

# Department alias map
DEPT_ALIASES = {
    "cse": "Computer Science and Engineering",
    "computer science": "Computer Science and Engineering",
    "it": "Information Technology",
    "information tech": "Information Technology",
    "mech": "Mechanical Engineering",
    "mechanical": "Mechanical Engineering",
    "civil": "Civil Engineering",
    "eee": "Electrical and Electronics Engineering",
    "ece": "Electronics and Communication Engineering",
    "eie": "Electronics and Instrumentation Engineering",
    "csd": "Computer Science and Design",
    "chemical": "Chemical Engineering",
    "food tech": "Food Technology",
    "mechatronics": "Mechatronics Engineering",
    "automile": "Automobile Engineering",
    "ai": "Artificial Intelligence",
    "artificial intelligence": "Artificial Intelligence"
}

# Language mapping
LANGUAGE_MAP = {
    "en": "English",
    "ta": "Tamil",
    "hi": "Hindi",
    "te": "Telugu",
    "ml": "Malayalam",
    "kn": "Kannada"
}

# --- Data Models ---
class ChatRequest(BaseModel):
    session_id: str
    message: str
    language: str = "auto"

# --- Calendar System ---
class CollegeCalendar:
    def __init__(self, calendar_data: Dict[str, Dict[str, str]]):
        self.calendar = calendar_data
        self.date_format = "%Y-%m-%d"
    
    def is_working_day(self, date_str: str) -> Tuple[bool, str]:
        date_entry = self.calendar.get(date_str)
        if not date_entry:
            return (False, "Date not found in calendar")
        return (date_entry["type"] == "Working", date_entry["reason"])
    
    def get_upcoming_holidays(self, days_ahead: int = 30) -> List[Dict[str, str]]:
        today = datetime.now().date()
        end_date = today + timedelta(days=days_ahead)
        upcoming_holidays = []
        
        for date_str, info in self.calendar.items():
            try:
                date_obj = datetime.strptime(date_str, self.date_format).date()
                if today <= date_obj <= end_date and info["type"] == "Holiday":
                    upcoming_holidays.append({
                        "date": date_str,
                        "day": info["day"],
                        "reason": info["reason"]
                    })
            except ValueError:
                continue
        
        upcoming_holidays.sort(key=lambda x: x["date"])
        return upcoming_holidays
    
    def find_long_weekends(self, days_ahead: int = 90) -> List[Dict[str, Any]]:
        today = datetime.now().date()
        end_date = today + timedelta(days=days_ahead)
        date_entries = []
        
        for date_str, info in self.calendar.items():
            try:
                date_obj = datetime.strptime(date_str, self.date_format).date()
                if today <= date_obj <= end_date:
                    date_entries.append((date_obj, info))
            except ValueError:
                continue
        
        date_entries.sort(key=lambda x: x[0])
        long_weekends = []
        current_streak = []
        
        for date_obj, info in date_entries:
            if info["type"] == "Holiday":
                if not current_streak or (date_obj - current_streak[-1][0]).days == 1:
                    current_streak.append((date_obj, info))
                else:
                    if len(current_streak) >= 3:
                        long_weekends.append(self._format_long_weekend(current_streak))
                    current_streak = [(date_obj, info)]
            else:
                if current_streak and len(current_streak) >= 3:
                    long_weekends.append(self._format_long_weekend(current_streak))
                current_streak = []
        
        if current_streak and len(current_streak) >= 3:
            long_weekends.append(self._format_long_weekend(current_streak))
        
        return long_weekends
    
    def _format_long_weekend(self, streak: List[Tuple[datetime.date, Dict[str, str]]]) -> Dict[str, Any]:
        start_date = streak[0][0]
        end_date = streak[-1][0]
        reasons = [info["reason"] for _, info in streak]
        
        return {
            "start_date": start_date.strftime(self.date_format),
            "end_date": end_date.strftime(self.date_format),
            "duration_days": len(streak),
            "reasons": reasons,
            "days": [date.strftime("%A") for date, _ in streak]
        }
    
    def get_date_info(self, date_str: str) -> Dict[str, Any]:
        if date_str in self.calendar:
            info = self.calendar[date_str].copy()
            info["is_working"] = info["type"] == "Working"
            return info
        
        try:
            date_obj = datetime.strptime(date_str, self.date_format)
            day_of_week = date_obj.strftime("%A")
            
            if day_of_week in ["Saturday", "Sunday"]:
                return {
                    "day": day_of_week,
                    "type": "Holiday",
                    "reason": "Weekly Holiday",
                    "is_working": False,
                    "note": "Inferred from day of week"
                }
            else:
                return {
                    "day": day_of_week,
                    "type": "Working",
                    "reason": "Normal Working Day",
                    "is_working": True,
                    "note": "Inferred from day of week"
                }
        except ValueError:
            return {"error": "Invalid date format. Use YYYY-MM-DD"}

# --- Enhanced Utility Functions ---
def chunk_text_semantic(text: str, max_chars: int = 1000, overlap: int = 200) -> List[str]:
    """Enhanced chunking that respects sentence boundaries"""
    sentences = re.split(r'(?<=[.!?])\s+', text)
    chunks = []
    current_chunk = []
    current_length = 0
    
    for sentence in sentences:
        sentence_length = len(sentence)
        if current_length + sentence_length <= max_chars:
            current_chunk.append(sentence)
            current_length += sentence_length + 1
        else:
            if current_chunk:
                chunks.append(" ".join(current_chunk))
            current_chunk = [sentence]
            current_length = sentence_length
    
    if current_chunk:
        chunks.append(" ".join(current_chunk))
    
    return chunks

def get_hod_from_message(message: str) -> str:
    msg_lower = message.lower()

    for alias, dept in DEPT_ALIASES.items():
        if alias in msg_lower:
            for hod in HOD_DATA["hods"]:
                if hod["department"].lower() == dept.lower():
                    return f"HOD of {hod['department']} is {hod['hod_name']}. Email: {hod['email']}, Contact: {hod['contact']}"

    for hod in HOD_DATA["hods"]:
        if hod["department"].lower() in msg_lower:
            return f"HOD of {hod['department']} is {hod['hod_name']}. Email: {hod['email']}, Contact: {hod['contact']}"

    return "Sorry, I could not find the HOD details for that department."

def extract_text_from_pdf(path: str) -> str:
    text = []
    try:
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                txt = page.extract_text()
                if txt:
                    text.append(txt)
    except Exception as e:
        logger.error(f"PDF read error: {path}, {e}")
    return "\n".join(text)

def extract_text_from_docx(path: str) -> str:
    try:
        doc = Document(path)
        return "\n".join([p.text for p in doc.paragraphs if p.text.strip()])
    except Exception as e:
        logger.error(f"DOCX read error: {path}, {e}")
        return ""

def extract_text_from_ppt(path: str) -> str:
    try:
        import zipfile
        text = []
        with zipfile.ZipFile(path, 'r') as pptx:
            slide_files = [f for f in pptx.namelist() if f.startswith('ppt/slides/slide')]
            for slide_file in slide_files:
                try:
                    with pptx.open(slide_file) as slide:
                        content = slide.read().decode('utf-8', errors='ignore')
                        text_matches = re.findall(r'<a:t[^>]*>(.*?)</a:t>', content)
                        text.extend(text_matches)
                except:
                    continue
        return "\n".join(text) if text else ""
    except Exception as e:
        logger.error(f"PPT read error: {path}, {e}")
        return ""

def read_text_file(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors='ignore') as f:
            return f.read()
    except Exception as e:
        logger.error(f"TXT read error: {path}, {e}")
        return ""

def create_advanced_index(embeddings: np.ndarray, index_path: str = INDEX_PATH):
    """Create HNSW index for better performance"""
    d = embeddings.shape[1]
    index = faiss.IndexHNSWFlat(d, 32)
    index.hnsw.efConstruction = 200
    faiss.normalize_L2(embeddings)
    index.add(embeddings)
    faiss.write_index(index, index_path)
    return index

def build_index(docs_folder: str = DOCS_DIR, index_path: str = INDEX_PATH, meta_path: str = META_PATH):
    global embedder
    os.makedirs(docs_folder, exist_ok=True)
    embedder = SentenceTransformer(EMB_MODEL)
    embeddings = []
    metas = []
    
    files = [f for f in os.listdir(docs_folder) if os.path.isfile(os.path.join(docs_folder, f))]
    
    if not files:
        logger.warning(f"No files found in '{docs_folder}'")
        return
    
    for fname in sorted(files):
        path = os.path.join(docs_folder, fname)
        lower = fname.lower()
        text = ""
        
        if lower.endswith(".pdf"):
            text = extract_text_from_pdf(path)
        elif lower.endswith((".doc", ".docx")):
            text = extract_text_from_docx(path)
        elif lower.endswith((".ppt", ".pptx")):
            text = extract_text_from_ppt(path)
        elif lower.endswith((".txt", ".md", ".rtf")):
            text = read_text_file(path)
        else:
            logger.info(f"Skipping unknown file type: {fname}")
            continue
        
        if not text.strip():
            logger.info(f"Skipping empty file: {fname}")
            continue
        
        chunks = chunk_text_semantic(text)
        for i, chunk in enumerate(chunks):
            emb = embedder.encode(chunk, convert_to_numpy=True).astype("float32")
            embeddings.append(emb)
            metas.append({"source": fname, "chunk_id": i, "text": chunk[:4000]})
        
        logger.info(f"Processed {fname}: {len(chunks)} chunks")
    
    if not embeddings:
        logger.warning("No documents processed.")
        return
    
    X = np.vstack(embeddings)
    create_advanced_index(X, index_path)
    
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(metas, f, ensure_ascii=False, indent=2)
    
    logger.info(f"Index built -> {index_path}, meta -> {meta_path} with {len(metas)} chunks.")

def load_index(index_path: str = INDEX_PATH, meta_path: str = META_PATH):
    global embedder, faiss_index, meta_list
    if embedder is None:
        embedder = SentenceTransformer(EMB_MODEL)
    
    if not os.path.exists(index_path) or not os.path.exists(meta_path):
        raise FileNotFoundError("Index or meta file not found. Run ingest first.")
    
    faiss_index = faiss.read_index(index_path)
    with open(meta_path, "r", encoding="utf-8") as f:
        meta_list = json.load(f)
    logger.info(f"Index and metadata loaded. chunks: {len(meta_list)}")

def detect_lang(text: str) -> str:
    try:
        lang = detect(text)
        # Map similar languages to supported ones
        if lang in LANGUAGE_MAP:
            return lang
        # Handle similar language codes
        if lang.startswith('zh'):
            return 'en'  # Default to English for Chinese
        if lang in ['mr', 'bn', 'gu', 'pa', 'ur']:
            return 'hi'  # Map related Indian languages to Hindi
        return 'en'  # Default to English
    except:
        return "en"

def translate_text(text: str, src: str = "auto", tgt: str = "en") -> str:
    if not text or src == tgt:
        return text
    try:
        return GoogleTranslator(source=src, target=tgt).translate(text)
    except Exception as e:
        logger.error(f"Translation error: {e}")
        return text

def translate_response(response: str, target_lang: str) -> str:
    if target_lang == "en" or not response.strip():
        return response
    try:
        return GoogleTranslator(source="auto", target=target_lang).translate(response)
    except Exception as e:
        logger.error(f"Translation error: {e}")
        return response

def query_index(question_en: str, top_k: int = TOP_K) -> List[Tuple[dict, float]]:
    global embedder, faiss_index, meta_list
    if embedder is None or faiss_index is None or meta_list is None:
        return []
    
    q = embedder.encode(question_en, convert_to_numpy=True).astype("float32")
    q = q.reshape(1, -1)
    faiss.normalize_L2(q)
    D, I = faiss_index.search(q, top_k)
    
    results = []
    for score, idx in zip(D[0], I[0]):
        if idx >= 0 and idx < len(meta_list):
            meta = meta_list[idx]
            results.append((meta, float(score)))
    
    return results

def is_hod_query(message: str) -> bool:
    """Check if the message is specifically about HOD information"""
    hod_keywords = ['hod', 'head of department', 'department head', 'contact hod', 'who is hod', 'hod of']
    message_lower = message.lower()
    
    # Check for HOD keywords
    has_hod_keyword = any(keyword in message_lower for keyword in hod_keywords)
    
    # Check for department names
    has_department = any(dept.lower() in message_lower for dept in DEPT_ALIASES.keys()) or \
                    any(dept.lower() in message_lower for dept in [hod['department'].lower() for hod in HOD_DATA['hods']])
    
    return has_hod_keyword and has_department

def is_calendar_query(message: str) -> bool:
    """Check if the message is specifically about calendar information"""
    calendar_keywords = [
        'calendar', 'holiday', 'working day', 'vacation', 'schedule', 'date',
        'long weekend', 'upcoming holiday', 'next holiday', 'is today holiday',
        'is tomorrow holiday', 'working days', 'holidays list'
    ]
    
    date_patterns = [
        r'\d{4}-\d{2}-\d{2}',  # YYYY-MM-DD
        r'\d{1,2}/\d{1,2}/\d{4}',  # MM/DD/YYYY
        r'\d{1,2}-\d{1,2}-\d{4}',  # MM-DD-YYYY
        r'today', 'tomorrow', 'next week', 'next month'
    ]
    
    message_lower = message.lower()
    
    # Check for calendar keywords
    has_calendar_keyword = any(keyword in message_lower for keyword in calendar_keywords)
    
    # Check for date patterns
    has_date_pattern = any(re.search(pattern, message_lower) for pattern in date_patterns)
    
    return has_calendar_keyword or has_date_pattern

def is_general_query(message: str) -> bool:
    """Check if the message is a general conversation query that should go to Gemini"""
    general_keywords = [
        'how are you', 'good morning', 'good afternoon', 'good evening', 'hello', 'hi', 'hey',
        'thank you', 'thanks', 'goodbye', 'bye', 'see you', 'what\'s up', 'how do you do',
        'how is it going', 'how have you been', 'what\'s new', 'how\'s everything'
    ]
    
    message_lower = message.lower()
    
    # Check for general conversation keywords
    return any(keyword in message_lower for keyword in general_keywords)

def get_gemini_response_direct(question: str, target_lang: str) -> str:
    """Get response directly from Gemini API without any local context"""
    try:
        language_name = LANGUAGE_MAP.get(target_lang, "English")
        prompt = f"""
        You are a helpful campus assistant for Kongu Engineering College. 
        Please answer the following question in {language_name} in a helpful and informative manner.
        
        QUESTION: {question}
        
        Please provide a comprehensive and accurate response in {language_name}.
        If you don't have specific information, be honest about it but still try to be helpful.
        """
        
        response = gemini_model.generate_content(prompt)
        return response.text
    except Exception as e:
        logger.error(f"Gemini direct response error: {e}")
        fallback = "I apologize, but I'm having trouble generating a response at the moment. Please try again later."
        return translate_response(fallback, target_lang)

def refine_with_gemini(question: str, context: str, target_lang: str, previous_results: List[str] = None) -> str:
    """Use Gemini to refine and enhance the response in the target language"""
    language_name = LANGUAGE_MAP.get(target_lang, "English")
    
    prompt = f"""
    Based on the following context from college documents, provide a comprehensive and well-structured answer to the question.
    Please respond in {language_name}.

    QUESTION: {question}

    CONTEXT FROM DOCUMENTS:
    {context}

    {"PREVIOUS SEARCH RESULTS: " + ' | '.join(previous_results) if previous_results else ""}

    Please provide:
    1. A clear, direct answer to the question in {language_name}
    2. Additional relevant information from the context
    3. Proper formatting with bullet points or numbered lists where appropriate
    4. Source attribution if available

    Answer in a professional and informative tone in {language_name}.
    """
    
    try:
        response = gemini_model.generate_content(prompt)
        return response.text
    except Exception as e:
        logger.error(f"Gemini refinement error: {e}")
        # Fallback to simple translation
        fallback_response = f"I found this information:\n\n{context}\n\nSource: Document"
        return translate_response(fallback_response, target_lang)

def append_log(session_id: str, user: str, bot: str, sources: list, language: str):
    entry = {
        "session_id": session_id,
        "user": user,
        "bot": bot,
        "sources": sources,
        "language": language,
        "time": datetime.now(timezone.utc).isoformat()
    }
    
    logs = []
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                logs = json.load(f)
        except:
            logs = []
    
    logs.append(entry)
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=2)

def process_calendar_query(message: str, calendar: CollegeCalendar, target_lang: str) -> str:
    message_lower = message.lower()
    
    date_pattern = r'(\d{4}-\d{2}-\d{2})'
    date_matches = re.findall(date_pattern, message)
    
    if date_matches:
        date_str = date_matches[0]
        info = calendar.get_date_info(date_str)
        if "error" in info:
            return f"Error: {info['error']}"
        
        status = "Working Day" if info["is_working"] else "Holiday"
        response = f"On {date_str} ({info['day']}): {status}\nReason: {info['reason']}"
        return translate_response(response, target_lang)
    
    if "upcoming holiday" in message_lower or "next holiday" in message_lower:
        holidays = calendar.get_upcoming_holidays(30)
        if not holidays:
            return translate_response("No upcoming holidays in the next 30 days.", target_lang)
        
        response = "📅 Upcoming Holidays:\n\n"
        for holiday in holidays[:5]:
            response += f"• {holiday['date']} ({holiday['day']}): {holiday['reason']}\n"
        return translate_response(response, target_lang)
    
    if "long weekend" in message_lower:
        long_weekends = calendar.find_long_weekends(180)
        if not long_weekends:
            return translate_response("No long weekends (3+ days) in the next 6 months.", target_lang)
        
        response = "🏖️ Long Weekends:\n\n"
        for lw in long_weekends:
            response += f"• {lw['start_date']} to {lw['end_date']} ({lw['duration_days']} days): {', '.join(lw['reasons'])}\n"
        return translate_response(response, target_lang)
    
    if "calendar" in message_lower or "holiday" in message_lower:
        response = "I can help with calendar queries. Ask me about:\n• Specific dates (e.g., '2025-08-15')\n• Upcoming holidays\n• Long weekends\n• Working day status"
        return translate_response(response, target_lang)
    
    return translate_response("I'm not sure what calendar information you're looking for.", target_lang)

# --- FastAPI app ---
app = FastAPI(title="Enhanced Campus Multilingual Chatbot")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.post("/chat")
def chat_endpoint(req: ChatRequest):
    global faiss_index, meta_list, calendar_obj
    
    if faiss_index is None or meta_list is None:
        raise HTTPException(status_code=503, detail="Index not loaded. Please run ingest first.")
    
    session_id = req.session_id.strip()
    message = req.message.strip()
    requested_language = req.language.strip().lower()
    
    if not message:
        return {"reply": "Please provide a message.", "escalated": False, "language": "en"}
    
    # Detect user language if auto mode is selected
    if requested_language == "auto":
        detected_lang = detect_lang(message)
    else:
        detected_lang = requested_language
    
    # Store language preference in session
    if session_id not in session_history:
        session_history[session_id] = {"language": detected_lang, "messages": []}
    else:
        session_history[session_id]["language"] = detected_lang
    
    # Translate message to English for processing if needed
    if detected_lang != "en":
        message_en = translate_text(message, src=detected_lang, tgt="en")
    else:
        message_en = message

    # Initialize calendar
    if calendar_obj is None:
        calendar_obj = CollegeCalendar(CALENDAR_DATA)
    
    # --- General conversation queries ---
    if is_general_query(message_en):
        gemini_reply = get_gemini_response_direct(message_en, detected_lang)
        sources_info = [{"source": "Gemini API", "score": 1.0}]
        
        append_log(session_id, message, gemini_reply, sources_info, detected_lang)
        session_history[session_id]["messages"].append({"user": message, "bot": gemini_reply})
        
        return {
            "reply": gemini_reply,
            "escalated": True,
            "sources": sources_info,
            "language": detected_lang
        }
    
    # --- HOD queries ---
    if is_hod_query(message_en):
        if "all" in message_en.lower():
            reply = json.dumps(HOD_DATA, indent=2)
        else:
            reply = get_hod_from_message(message_en)
        
        # Translate response to detected language
        reply_translated = translate_response(reply, detected_lang)
        append_log(session_id, message, reply_translated, [{"source": "HOD_JSON"}], detected_lang)
        session_history[session_id]["messages"].append({"user": message, "bot": reply_translated})
        return {"reply": reply_translated, "escalated": False, "sources": [{"source": "HOD_JSON"}], "language": detected_lang}
    
    # --- Calendar queries ---
    if is_calendar_query(message_en):
        reply = process_calendar_query(message_en, calendar_obj, detected_lang)
        sources_info = [{"source": "College Calendar"}]
        append_log(session_id, message, reply, sources_info, detected_lang)
        session_history[session_id]["messages"].append({"user": message, "bot": reply})
        return {"reply": reply, "escalated": False, "sources": sources_info, "language": detected_lang}
    
    # --- Document search ---
    results = query_index(message_en, top_k=TOP_K)
    top_score = results[0][1] if results else 0.0
    has_good_local_results = top_score >= SCORE_THRESHOLD

    if has_good_local_results:
        # Combine top results for context
        context = "\n\n".join([f"Source: {meta['source']}\n{meta['text']}" for meta, score in results[:3]])
        previous_results = [meta['text'][:200] for meta, score in results[:3]]
        
        # Refine with Gemini in the target language
        refined_reply = refine_with_gemini(message_en, context, detected_lang, previous_results)
        
        sources_info = [{"source": meta["source"], "score": score} for meta, score in results[:3]]
        
        append_log(session_id, message, refined_reply, sources_info, detected_lang)
        session_history[session_id]["messages"].append({"user": message, "bot": refined_reply})
        
        return {
            "reply": refined_reply,
            "escalated": False,
            "sources": sources_info,
            "language": detected_lang
        }
    else:
        # --- Direct Gemini API response for everything else ---
        gemini_reply = get_gemini_response_direct(message_en, detected_lang)
        sources_info = [{"source": "Gemini API", "score": 1.0}]
        
        append_log(session_id, message, gemini_reply, sources_info, detected_lang)
        session_history[session_id]["messages"].append({"user": message, "bot": gemini_reply})
        
        return {
            "reply": gemini_reply,
            "escalated": True,  # Mark as escalated since it's using external API
            "sources": sources_info,
            "language": detected_lang
        }

@app.get("/history/{session_id}")
def get_history(session_id: str):
    if session_id in session_history:
        return {"session_id": session_id, "history": session_history[session_id]["messages"], "language": session_history[session_id]["language"]}
    return {"session_id": session_id, "history": [], "language": "en"}

@app.post("/ingest")
def ingest_endpoint():
    try:
        build_index()
        load_index()
        return {"status": "ingest completed successfully", "chunks": len(meta_list) if meta_list else 0}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ingest failed: {str(e)}")

@app.get("/health")
def health_check():
    return {
        "status": "healthy" if faiss_index is not None and meta_list is not None else "index_not_loaded",
        "chunks_loaded": len(meta_list) if meta_list else 0,
        "index_loaded": faiss_index is not None,
        "calendar_loaded": calendar_obj is not None
    }

@app.get("/stats")
def get_stats():
    return {
        "total_sessions": len(session_history),
        "total_chunks": len(meta_list) if meta_list else 0,
        "index_type": "HNSW" if faiss_index else "None",
        "supported_languages": list(LANGUAGE_MAP.keys())
    }

@app.get("/languages")
def get_supported_languages():
    return {"languages": LANGUAGE_MAP}

def main():
    parser = argparse.ArgumentParser(description="Enhanced Campus Chatbot with Document Search and Gemini Fallback")
    parser.add_argument("cmd", choices=["ingest", "serve"], help="ingest -> build index; serve -> start API")
    parser.add_argument("--host", default="0.0.0.0", help="Server host address")
    parser.add_argument("--port", type=int, default=8000, help="Server port")
    parser.add_argument("--reload", action="store_true", help="Enable hot reload (development)")
    
    args = parser.parse_args()

    if args.cmd == "ingest":
        print("Starting document ingestion...")
        build_index()
        print("Ingest completed successfully!")
        print("You can now run 'python bot.py serve' to start the server")
        
    elif args.cmd == "serve":
        try:
            load_index()
            print(f"🚀 Server starting on http://{args.host}:{args.port}")
            print("📊 Health check: /health")
            print("📈 Statistics: /stats")
            print("🌐 Supported languages: /languages")
            print("💬 Chat endpoint: POST /chat")
            print("📖 History: GET /history/{session_id}")
            print("📥 Ingest: POST /ingest")
            
            uvicorn.run(
                app, 
                host=args.host, 
                port=args.port, 
                reload=args.reload,
                log_level="info"
            )
        except Exception as e:
            logger.error(f"Failed to start server: {e}")
            sys.exit(1)

if __name__ == "__main__":
    main()