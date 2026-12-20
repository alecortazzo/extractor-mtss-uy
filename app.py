import streamlit as st
import os
import re
import time
import csv
import json
import shutil
import requests
import pandas as pd
from bs4 import BeautifulSoup
from urllib.parse import urljoin, urlparse
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

# --- CONFIGURACIÓN DE PÁGINA STREAMLIT ---
st.set_page_config(
    page_title="Extractor MTSS - Consejos de Salarios",
    page_icon="💼",
    layout="wide"
)

# --- ESTILOS PERSONALIZADOS (PALETA DE COLORES) ---
st.markdown("""
    <style>
    /* Encabezados en azul profundo */
    h1, h2, h3 {
        color: #0F1941 !important;
    }

    /* Botón principal con borde cian y efecto hover */
    div.stButton > button {
        background-color: #2175D9;
        color: #FFFFFF;
        border: 2px solid #00D7FF;
        border-radius: 8px;
        font-weight: 600;
        padding: 0.5rem 1.2rem;
        transition: all 0.2s ease-in-out;
    }
    div.stButton > button:hover {
        background-color: #4E90E1;
        border-color: #00D7FF;
        color: #FFFFFF;
    }

    /* Botones de descarga */
    div.stDownloadButton > button {
        background-color: #404767;
        color: #FFFFFF;
        border: 2px solid #00D7FF;
        border-radius: 8px;
        font-weight: 600;
    }
    div.stDownloadButton > button:hover {
        background-color: #2175D9;
        color: #FFFFFF;
    }

    /* Etiquetas del selector múltiple (Grupo_01, Grupo_02...) */
    span[data-baseweb="tag"] {
        background-color: #4E90E1 !important;
        color: #FFFFFF !important;
        border-radius: 6px;
    }

    /* Barra lateral con acento lateral cian y buen contraste */
    section[data-testid="stSidebar"] {
        background-color: #0F1941;
        border-right: 3px solid #00D7FF;
    }
    section[data-testid="stSidebar"] label,
    section[data-testid="stSidebar"] h1,
    section[data-testid="stSidebar"] h2,
    section[data-testid="stSidebar"] h3,
    section[data-testid="stSidebar"] p {
        color: #FFFFFF !important;
    }

    /* Bordes y detalles secundarios */
    .stAlert {
        background-color: #A6C8F0 !important;
        color: #0F1941 !important;
        border-left: 4px solid #2175D9 !important;
    }

    /* Ocultar menú y pie de página por defecto de Streamlit */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    </style>
""", unsafe_allow_html=True)

# --- CONTROL DE ACCESO POR CONTRASEÑA ---
def verificar_acceso():
    if "autenticado" not in st.session_state:
        st.session_state.autenticado = False

    if not st.session_state.autenticado:
        st.title("🔒 Acceso Restringido")
        st.markdown("Ingresa la contraseña para acceder al **Extractor MTSS**.")
        clave = st.text_input("Contraseña:", type="password")
        if st.button("Entrar"):
            if clave == st.secrets.get("PASSWORD_APP", ""):
                st.session_state.autenticado = True
                st.rerun()
            else:
                st.error("Contraseña incorrecta.")
        st.stop()

verificar_acceso()

# --- CONTENIDO PRINCIPAL ---
st.title("💼 Extractor de Documentos - Consejos de Salarios MTSS")
st.markdown("""
Esta herramienta web permite buscar, registrar y descargar de forma automática las actas, decretos y documentos 
más recientes publicados en el portal del **Ministerio de Trabajo y Seguridad Social (gub.uy)**.
""")

# --- PARÁMETROS EN LA INTERFAZ LATERAL (SIDEBAR) ---
st.sidebar.header("Configuración del Escaneo")

modo = st.sidebar.selectbox(
    "Modo de Ejecución",
    options=["SOLO_NUEVOS", "COMPLETO"],
    help="SOLO_NUEVOS: Descarga únicamente lo que no se haya bajado en ejecuciones anteriores. COMPLETO: Re-descarga el archivo vigente de cada sección."
)

historial_subido = st.sidebar.file_uploader("Cargar historial previo (historial_urls.json) - Opcional", type=["json"])

DOWNLOAD_DIR = "descargas_mtss"
HISTORIAL_FILE = "historial_urls.json"
CSV_LOG = os.path.join(DOWNLOAD_DIR, "registro_mtss.csv")
ZIP_OUTPUT_NAME = "actas_mtss_resultado"

# Inicializar variables
historial_descargas = set()
if historial_subido is not None:
    try:
        historial_descargas = set(json.load(historial_subido))
        st.sidebar.success(f"Cargadas {len(historial_descargas)} URLs previas del historial.")
    except Exception as e:
        st.sidebar.error(f"Error al leer el historial subido: {e}")
elif os.path.exists(HISTORIAL_FILE):
    try:
        with open(HISTORIAL_FILE, 'r', encoding='utf-8') as f:
            historial_descargas = set(json.load(f))
    except:
        pass

# Diccionario de grupos (Nivel 1)
GRUPOS_MTSS = {
    "Grupo_01": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/1-procesamiento-conservacion-alimentos-bebidas-tabaco",
    "Grupo_02": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/2-industria-frigorifica",
    "Grupo_03": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/3-pesca",
    "Grupo_04": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/4-industria-textil",
    "Grupo_05": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/5-industrias-del-cuero-vestimenta-calzado",
    "Grupo_06": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/6-industria-madera-celulosa-papel",
    "Grupo_07": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/7-industria-quimica-del-medicamento-farmaceutica-combustibles-anexos",
    "Grupo_08": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/8-industria-productos-metalicos-maquinarias-equipo",
    "Grupo_09": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/9-industria-construccion-actividades-complementarias",
    "Grupo_10": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/10-comercio-general",
    "Grupo_11": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/11-comercio-minorista-alimentacion",
    "Grupo_12": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/12-hoteles-restoranes-bares",
    "Grupo_13": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/13-transporte-almacenamiento",
    "Grupo_14": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/14-intermediacion-financiera-seguros-pensiones",
    "Grupo_15": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/15-servicios-salud-anexos",
    "Grupo_16": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/16-servicios-ensenanza",
    "Grupo_17": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/17-industria-grafica",
    "Grupo_18": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/18-servicios-culturales-esparcimiento-comunicaciones",
    "Grupo_19": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/19-servicios-profesionales-tecnicos-especializados-incluidos-otros-grupos",
    "Grupo_20": "https://www.gub.uy/ministerio-trabajo-seguridad-social/tematica/20-entidades-gremiales-sociales-deportivas",
}

# --- FUNCIONES ---
def get_soup(url):
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    try:
        r = requests.get(url, headers=headers, timeout=15)
        return BeautifulSoup(r.text, 'html.parser') if r.status_code == 200 else None
    except:
        return None

def limpiar_nombre(texto):
    limpio = "".join(c for c in texto if c.isalnum() or c in (' ', '_', '-')).strip()
    return re.sub(r'\s+', '_', limpio)[:60]

def obtener_contenedor_principal(soup):
    main = soup.find('div', class_='Page-body') or soup.find('div', class_='col-md-8') or soup.find('main')
    return main if main else soup

def registrar_log(grupo, ruta, estado, detalle):
    file_exists = os.path.isfile(CSV_LOG)
    with open(CSV_LOG, mode='a', newline='', encoding='utf-8') as f:
        writer = csv.writer(f)
        if not file_exists:
            writer.writerow(['Grupo', 'Ruta', 'Estado', 'Detalle'])
        writer.writerow([grupo, " > ".join(ruta), estado, detalle])

def descargar_archivo(url, ruta_nombres, nombre_archivo, grupo_key, status_placeholder):
    if modo == "SOLO_NUEVOS" and url in historial_descargas:
        status_placeholder.write(f"⏭️ Omitido por historial: {nombre_archivo}")
        registrar_log(grupo_key, ruta_nombres, "OMITIDO_SIN_CAMBIOS", url)
        return False

    try:
        prefijo = "_".join([limpiar_nombre(n) for n in ruta_nombres])
        clean_file = limpiar_nombre(nombre_archivo)
        ext = url.split('.')[-1].split('?')[0].lower()
        if len(ext) > 4 or not ext.isalpha():
            ext = "pdf"
        filename = f"{prefijo}__{clean_file}.{ext}"
        filepath = os.path.join(DOWNLOAD_DIR, filename)

        headers = {"User-Agent": "Mozilla/5.0"}
        r = requests.get(url, headers=headers, stream=True, timeout=20)
        if r.status_code == 200:
            with open(filepath, 'wb') as f:
                for chunk in r.iter_content(8192):
                    f.write(chunk)
            status_placeholder.write(f"💾 Descargado: {filename}")
            registrar_log(grupo_key, ruta_nombres, "DESCARGADO", filename)
            historial_descargas.add(url)
            return True
    except Exception as e:
        status_placeholder.write(f"❌ Error descarga {nombre_archivo}: {e}")
        registrar_log(grupo_key, ruta_nombres, "ERROR_DESCARGA", url)
    return False

def generar_pdf_respaldo(url, ruta_nombres, soup, grupo_key, status_placeholder):
    try:
        prefijo = "_".join([limpiar_nombre(n) for n in ruta_nombres])
        filename = f"{prefijo}__respaldo.pdf"
        filepath = os.path.join(DOWNLOAD_DIR, filename)

        main_content = obtener_contenedor_principal(soup)
        texto = " ".join(main_content.get_text(separator=" ").split())

        doc = SimpleDocTemplate(filepath, pagesize=letter)
        styles = getSampleStyleSheet()
        story = [
            Paragraph(f"<b>Respaldo: {' > '.join(ruta_nombres)}</b>", styles['Title']),
            Spacer(1, 12),
            Paragraph(f"<b>URL:</b> {url}", styles['Normal']),
            Spacer(1, 12),
            Paragraph(texto[:3000], styles['BodyText'])
        ]
        doc.build(story)
        status_placeholder.write(f"📄 PDF Respaldo Creado: {filename}")
        registrar_log(grupo_key, ruta_nombres, "RESPALDO_PDF", filename)
    except Exception as e:
        status_placeholder.write(f"❌ Error creando respaldo para {url}: {e}")
        registrar_log(grupo_key, ruta_nombres, "ERROR_RESPALDO", url)

def es_link_valido(href, base_url):
    full_url = urljoin(base_url, href)
    parsed = urlparse(full_url)
    if "gub.uy" not in parsed.netloc or "/ministerio-trabajo-seguridad-social/" not in parsed.path:
        return False
    if any(x in full_url.lower() for x in ['integrantes', 'facebook', 'twitter', 'whatsapp', 'mailto:', '#']):
        return False
    return True

def explorar_nivel(url, ruta_nombres, grupo_key, visitados, status_placeholder, profundidad=1, max_profundidad=4):
    url_base_sin_hash = url.split('#')[0].rstrip('/')
    if url_base_sin_hash in visitados or profundidad > max_profundidad:
        return
    visitados.add(url_base_sin_hash)

    paginas_a_leer = [url_base_sin_hash]
    paginas_procesadas = set()
    archivos_encontrados = []
    sub_links_encontrados = []
    ultima_soup = None

    while paginas_a_leer:
        pagina_actual = paginas_a_leer.pop(0)
        if pagina_actual in paginas_procesadas:
            continue
        paginas_procesadas.add(pagina_actual)

        soup = get_soup(pagina_actual)
        if not soup:
            continue
        ultima_soup = soup
        contenedor = obtener_contenedor_principal(soup)

        for a in contenedor.find_all('a', href=True):
            href = a['href']
            if any(href.lower().split('?')[0].endswith(ext) for ext in ('.pdf', '.doc', '.docx', '.xls', '.xlsx')):
                archivos_encontrados.append((urljoin(pagina_actual, href), a.get_text(strip=True) or "Acta"))

        if archivos_encontrados:
            break

        for a in contenedor.find_all('a', href=True):
            href = a['href']
            if '?page=' in href:
                url_pag = urljoin(pagina_actual, href).split('#')[0].rstrip('/')
                if url_pag not in paginas_procesadas and url_pag not in paginas_a_leer:
                    paginas_a_leer.append(url_pag)

        for a in contenedor.find_all('a', href=True):
            href = a['href']
            texto = a.get_text(strip=True)
            if '?page=' in href or not texto:
                continue
            full_url = urljoin(pagina_actual, href).split('#')[0].rstrip('/')
            if es_link_valido(href, pagina_actual) and '/tematica/' in full_url:
                if full_url not in visitados:
                    sub_links_encontrados.append((full_url, texto))

    if archivos_encontrados:
        url_reciente, nombre_reciente = archivos_encontrados[0]
        descargar_archivo(url_reciente, ruta_nombres, nombre_reciente, grupo_key, status_placeholder)
        return

    sub_links_unicos = list(dict.fromkeys(sub_links_encontrados))
    if sub_links_unicos:
        for sub_url, sub_texto in sub_links_unicos:
            explorar_nivel(sub_url, ruta_nombres + [sub_texto], grupo_key, visitados, status_placeholder, profundidad + 1, max_profundidad)
    elif ultima_soup:
        generar_pdf_respaldo(url_base_sin_hash, ruta_nombres, ultima_soup, grupo_key, status_placeholder)

# --- COMPONENTE PRINCIPAL INTERFAZ ---
grupos_seleccionados = st.multiselect(
    "Selecciona qué grupos de Consejos de Salarios deseas monitorear:",
    options=list(GRUPOS_MTSS.keys()),
    default=["Grupo_01"]
)

if st.button("🚀 Iniciar Escaneo y Descarga Web"):
    if not grupos_seleccionados:
        st.warning("Por favor, selecciona al menos un grupo.")
    else:
        if os.path.exists(DOWNLOAD_DIR):
            shutil.rmtree(DOWNLOAD_DIR)
        os.makedirs(DOWNLOAD_DIR, exist_ok=True)

        progreso = st.progress(0)
        consola = st.empty()
        total_g = len(grupos_seleccionados)

        for idx, g_key in enumerate(grupos_seleccionados):
            consola.info(f"Procesando {g_key}...")
            explorar_nivel(GRUPOS_MTSS[g_key], [g_key], g_key, set(), consola)
            progreso.progress(int((idx + 1) / total_g * 100))

        st.success("✨ ¡Proceso completado!")

        # Guardar historial local de ejecución
        with open(HISTORIAL_FILE, 'w', encoding='utf-8') as f:
            json.dump(list(historial_descargas), f, indent=2, ensure_ascii=False)

        # Crear ZIP
        shutil.make_archive(ZIP_OUTPUT_NAME, 'zip', DOWNLOAD_DIR)

        # Botón de Descargas del ZIP
        with open(ZIP_OUTPUT_NAME + ".zip", "rb") as file:
            st.download_button(
                label="📦 Descargar ZIP con Documentos y Reporte CSV",
                data=file,
                file_name="actas_mtss_resultado.zip",
                mime="application/zip"
            )

        # Mostrar Reporte
        if os.path.exists(CSV_LOG):
            st.subheader("📊 Resumen del Escaneo Actual")
            df = pd.read_csv(CSV_LOG)
            st.dataframe(df)

        # Permitir descargar el historial actualizado
        with open(HISTORIAL_FILE, "r", encoding="utf-8") as h_f:
            st.download_button(
                label="💾 Descargar Historial Actualizado (historial_urls.json)",
                data=h_f.read(),
                file_name="historial_urls.json",
                mime="application/json"
            )
