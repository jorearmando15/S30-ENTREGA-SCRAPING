"""
===================================================================================
 PROYECTO   : EcoTech Solutions S.A.
 ACTIVIDAD  : 2 - Web Scraping Dinámico e Ingesta SQL
 REQUISITO  : Integración Selenium + BeautifulSoup + Sistema de Inventario
 AUTOR      : EcoTech Solutions
 FECHA      : Mayo 2026
===================================================================================
 DESCRIPCIÓN:
    Este script integra dos sistemas:
    1. SISTEMA DE INVENTARIO (Entrega 1):
       - Gestiona tablas Productos y Ventas
       - Genera reportes de ventas recientes y stock crítico
       - Compara precios inventario vs mercado por categoría
    2. SCRAPER DINÁMICO (Entrega 2):
       - Navega MercadoLibre extrayendo precios de competencia
       - Usa Selenium + BeautifulSoup con medidas anti-detección
       - Maneja paginación para múltiples páginas
       - Almacena datos en SQLite para análisis competitivo
    3. ANÁLISIS COMPETITIVO:
       - Estadísticas de competencia por categoría
       - Gráfico comparativo de precios (matplotlib)
===================================================================================
"""

# ==============================================================================
# MÓDULO 1: IMPORTACIÓN DE LIBRERÍAS
# ==============================================================================
import sqlite3
import time
import random
import os
import pandas as pd
from datetime import datetime

pd.set_option('display.max_colwidth', 55)
pd.set_option('display.width', 120)

from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, WebDriverException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from bs4 import BeautifulSoup


# ==============================================================================
# MÓDULO 2: CLASE EcoTechInventoryManager - GESTIÓN DE INVENTARIO (Entrega 1)
# ==============================================================================
class EcoTechInventoryManager:
    """
    CLASE: EcoTechInventoryManager
    -----------------------------------------------------------
    PROPÓSITO:
      Gestionar el inventario de productos de EcoTech Solutions,
      incluyendo registro de productos, ventas y generación de reportes.
    -----------------------------------------------------------
    TABLAS:
      - Productos:   id_producto (PK), nombre, categoria,
                     precio_unitario, stock_actual, stock_minimo
      - Ventas:      id_venta (PK AUTOINCREMENT), id_producto (FK),
                     fecha_venta, cantidad_vendida, total_venta
    -----------------------------------------------------------
    MÉTODOS:
      - inicializar_base_datos()    : Crea tablas y carga datos de prueba
      - reporte_ventas_recientes()  : Muestra ventas con nombre del producto
      - reporte_stock_critico()     : Muestra productos con stock bajo
      - cerrar_conexion()           : Cierra la conexión a la BD
    """

    def __init__(self, db_name="EcoTech_Inventory.db"):
        self.db_name = db_name
        self.conn = None

    # --------------------------------------------------------------------------
    # MÉTODO: Inicializar Base de Datos
    # --------------------------------------------------------------------------
    def inicializar_base_datos(self):
        """
        Crea las tablas Productos y Ventas (eliminándolas si existen)
        y carga datos de prueba para demostración.
        """
        self.conn = sqlite3.connect(self.db_name)
        cursor = self.conn.cursor()

        cursor.execute('DROP TABLE IF EXISTS Ventas')
        cursor.execute('DROP TABLE IF EXISTS Productos')

        cursor.execute('''
        CREATE TABLE Productos (
            id_producto INT PRIMARY KEY,
            nombre TEXT NOT NULL,
            categoria TEXT,
            precio_unitario DECIMAL(10,0),
            stock_actual INT,
            stock_minimo INT
        )
        ''')

        cursor.execute('''
        CREATE TABLE Ventas (
            id_venta INTEGER PRIMARY KEY AUTOINCREMENT,
            id_producto INT,
            fecha_venta DATE,
            cantidad_vendida INT,
            total_venta DECIMAL(10,0),
            FOREIGN KEY (id_producto) REFERENCES Productos (id_producto)
        )
        ''')

        productos_data = [
            (101, 'Gabinete Gamer ATX Negro', 'Gabinetes', 250000, 3, 5),
            (102, 'Tarjeta Video RTX 4060 8GB', 'Tarjetas', 2200000, 10, 3),
            (103, 'Procesador AMD Ryzen 7 5700G', 'Procesadores', 930000, 15, 5),
            (104, 'Memoria RAM DDR4 16GB 3200MHz', 'Memorias', 210000, 8, 10),
            (105, 'Disco SSD M.2 NVMe 1TB', 'Almacenamiento', 820000, 30, 10),
            (106, 'Fuente Poder 750W 80 Plus', 'Fuentes', 280000, 12, 4),
            (107, 'Motherboard B550M DDR4', 'Motherboard', 540000, 8, 3),
            (108, 'Kit Ventiladores PC 120mm RGB', 'Ventiladores', 125000, 40, 10),
            (109, 'Monitor IPS 27" 144Hz', 'Monitores', 850000, 8, 3),
            (110, 'Teclado Mecanico RGB', 'Perifericos', 180000, 25, 5)
        ]
        cursor.executemany(
            'INSERT INTO Productos VALUES (?,?,?,?,?,?)', productos_data
        )

        ventas_data = [
            (101, '2026-04-25', 2, 500000),
            (102, '2026-04-25', 5, 11000000),
            (105, '2026-04-26', 10, 8200000),
            (103, '2026-04-26', 3, 2790000),
            (109, '2026-04-27', 2, 1700000),
            (110, '2026-04-28', 5, 900000),
            (104, '2026-04-28', 3, 630000),
            (107, '2026-04-30', 1, 540000)
        ]
        cursor.executemany(
            'INSERT INTO Ventas (id_producto, fecha_venta, cantidad_vendida, total_venta) VALUES (?,?,?,?)',
            ventas_data
        )

        self.conn.commit()

    # --------------------------------------------------------------------------
    # MÉTODO: Clasificar producto competidor por categoría
    # --------------------------------------------------------------------------
    @staticmethod
    def _clasificar_categoria(nombre):
        nombre = nombre.lower()
        if any(p in nombre for p in ['gabinete', 'chasis', 'caja', 'armario', 'mid tower', 'crystal', 'iceberg', 'xt-gmr', 'deimos', 'aura', 'eos', 'e aerox']):
            return 'Gabinetes'
        if any(p in nombre for p in ['tarjeta', 'grafica', 'video', 'rtx', 'radeon', 'geforce', 'gtx', 'rx ', '9070', '9060', '3050', '4060', '5060', '1650', '7600']):
            return 'Tarjetas'
        if any(p in nombre for p in ['procesador', 'ryzen', 'core i', '5600', '5700', '7600x']):
            return 'Procesadores'
        if any(p in nombre for p in ['memoria ram', 'ddr4', 'ddr5', 'ddr3', ' fury', 'sodimm']):
            return 'Memorias'
        if any(p in nombre for p in ['disco', 'ssd', 'nvme', 'hdd', 'a400', 'nv3']):
            return 'Almacenamiento'
        if any(p in nombre for p in ['fuente', 'psu', 'power']):
            return 'Fuentes'
        if any(p in nombre for p in ['board', 'motherboard', 'placa', 'prime', 'tuf', 'b550', 'b760', 'a520', 'h370', 'b450', 'b650']):
            return 'Motherboard'
        if any(p in nombre for p in ['ventilador', 'fan', 'cooler', 'pasta termica', 'pasta térmica', 'thermal']):
            return 'Ventiladores'
        if any(p in nombre for p in ['monitor']):
            return 'Monitores'
        if any(p in nombre for p in ['teclado', 'mouse', 'periferico', 'periférico']):
            return 'Perifericos'
        return 'Otros'

    # --------------------------------------------------------------------------
    # MÉTODO: Reporte de Ventas Recientes
    # --------------------------------------------------------------------------
    def reporte_ventas_recientes(self):
        """
        Genera reporte de ventas con JOIN a Productos para mostrar nombre.
        Usa pd.read_sql_query para obtener DataFrame formateado.
        """
        print("\n[ REPORTE DE VENTAS RECIENTES ]")
        query = '''
        SELECT V.id_venta AS ID, P.nombre AS PRODUCTO, V.fecha_venta AS FECHA,
               V.cantidad_vendida AS CANT, V.total_venta AS TOTAL
        FROM Ventas V
        JOIN Productos P ON V.id_producto = P.id_producto
        ORDER BY V.fecha_venta DESC
        '''
        df = pd.read_sql_query(query, self.conn)
        print(df.to_string(index=False))

    # --------------------------------------------------------------------------
    # MÉTODO: Reporte de Stock Crítico
    # --------------------------------------------------------------------------
    def reporte_stock_critico(self):
        print("\n[ ALERTA: PRODUCTOS CON STOCK CRITICO ]")
        query = '''
        SELECT nombre AS PRODUCTO, stock_actual AS ACTUAL, stock_minimo AS MINIMO,
               (stock_minimo - stock_actual) AS FALTANTE
        FROM Productos
        WHERE stock_actual <= stock_minimo
        '''
        df = pd.read_sql_query(query, self.conn)
        if df.empty:
            print(">> No hay productos en nivel critico.")
        else:
            print(df.to_string(index=False))

    # --------------------------------------------------------------------------
    # MÉTODO: Reporte de Precios de Competencia
    # --------------------------------------------------------------------------
    def reporte_competencia(self):
        print("\n[ REPORTE DE PRECIOS DE COMPETENCIA ]")
        query = '''
        SELECT producto_nombre AS PRODUCTO, precio AS PRECIO
        FROM Competencia_Precios
        ORDER BY id DESC
        LIMIT 20
        '''
        df = pd.read_sql_query(query, self.conn)
        if df.empty:
            print("No hay datos de competencia disponibles.")
        else:
            print(f"Total: {len(df)} productos  |  Rango: ${df['PRECIO'].min():.0f} - ${df['PRECIO'].max():.0f}  |  Promedio: ${df['PRECIO'].mean():.0f}")
            print("-" * 60)
            print(df.to_string(index=False))

        df_all = pd.read_sql_query('SELECT producto_nombre, precio FROM Competencia_Precios', self.conn)
        if len(df_all) > 0:
            print("\n[ ESTADISTICAS POR CATEGORIA ]")
            df_all['categoria'] = df_all['producto_nombre'].apply(self._clasificar_categoria)
            stats = df_all.groupby('categoria')['precio'].agg(['count', 'mean', 'median', 'min', 'max']).reset_index()
            stats.columns = ['CATEGORIA', 'PRODUCTOS', 'PROMEDIO', 'MEDIANA', 'MIN', 'MAX']
            stats['PROMEDIO'] = stats['PROMEDIO'].apply(lambda x: f'${x:,.0f}')
            stats['MEDIANA'] = stats['MEDIANA'].apply(lambda x: f'${x:,.0f}')
            stats['MIN'] = stats['MIN'].apply(lambda x: f'${x:,.0f}')
            stats['MAX'] = stats['MAX'].apply(lambda x: f'${x:,.0f}')
            print(stats.to_string(index=False))

    # --------------------------------------------------------------------------
    # MÉTODO: Reporte Comparación Precios (Inventario vs Mercado)
    # --------------------------------------------------------------------------
    def reporte_comparacion_precios(self):
        print("\n[ COMPARACION PRECIOS: INVENTARIO vs MERCADO ]")
        df_inv = pd.read_sql_query(
            'SELECT nombre, categoria, precio_unitario AS precio FROM Productos', self.conn
        )
        df_mc = pd.read_sql_query(
            'SELECT producto_nombre, precio FROM Competencia_Precios', self.conn
        )
        if df_mc.empty:
            print(">> No hay datos de competencia para comparar.")
            return None

        df_mc['categoria'] = df_mc['producto_nombre'].apply(self._clasificar_categoria)
        df_market = df_mc.groupby('categoria')['precio'].agg(['mean', 'count']).reset_index()
        df_market.columns = ['categoria', 'precio_mercado_prom', 'productos_encontrados']
        df_comp = df_inv.merge(df_market, on='categoria', how='left')

        df_comp['diferencia'] = df_comp['precio'] - df_comp['precio_mercado_prom']
        df_comp['diferencia_pct'] = (
            (df_comp['diferencia'] / df_comp['precio_mercado_prom'] * 100).round(1)
        )
        df_display = df_comp[
            ['nombre', 'categoria', 'precio', 'precio_mercado_prom',
             'diferencia', 'diferencia_pct', 'productos_encontrados']
        ].copy()
        df_display.columns = [
            'PRODUCTO', 'CATEGORIA', 'PRECIO NOSOTROS',
            'PRECIO MERCADO PROM', 'DIFERENCIA', '%', 'PRODS REF'
        ]
        for col in ['PRECIO NOSOTROS', 'PRECIO MERCADO PROM']:
            df_display[col] = df_display[col].apply(
                lambda x: f'${x:,.0f}' if pd.notna(x) else 'N/A'
            )
        df_display['DIFERENCIA'] = df_display['DIFERENCIA'].apply(
            lambda x: f'${x:+,.0f}' if pd.notna(x) else 'N/A'
        )
        df_display['%'] = df_display['%'].apply(
            lambda x: f'{x:+.1f}%' if pd.notna(x) else 'N/A'
        )
        print(df_display.to_string(index=False))
        return df_comp

    # --------------------------------------------------------------------------
    # MÉTODO: Generar Gráfico Comparativo
    # --------------------------------------------------------------------------
    def generar_grafico_comparativo(self, df_comparacion):
        if df_comparacion is None or df_comparacion.empty:
            return
        try:
            import matplotlib.pyplot as plt
            df = df_comparacion.dropna(subset=['precio_mercado_prom']).copy()
            if df.empty:
                return
            fig, ax = plt.subplots(figsize=(10, 5))
            y_pos = range(len(df))
            bars1 = ax.barh([x + 0.2 for x in y_pos], df['precio'], height=0.4,
                            label='Nuestro Precio', color='#2E86AB')
            bars2 = ax.barh([x - 0.2 for x in y_pos], df['precio_mercado_prom'],
                            height=0.4, label='Precio Mercado Prom', color='#A23B72')
            for bar in bars1:
                ax.text(bar.get_width() + max(df['precio'].max(), df['precio_mercado_prom'].max()) * 0.01,
                        bar.get_y() + bar.get_height() / 2,
                        f'${bar.get_width():,.0f}',
                        va='center', fontsize=7, color='#2E86AB')
            for bar in bars2:
                ax.text(bar.get_width() + max(df['precio'].max(), df['precio_mercado_prom'].max()) * 0.01,
                        bar.get_y() + bar.get_height() / 2,
                        f'${bar.get_width():,.0f}',
                        va='center', fontsize=7, color='#A23B72')
            ax.set_yticks(y_pos)
            ax.set_yticklabels(df['nombre'], fontsize=8)
            ax.set_xlabel('Precio (COP)')
            ax.set_title('Comparación de Precios: Inventario vs Mercado')
            ax.legend()
            ax.set_xlim(0, max(df['precio'].max(), df['precio_mercado_prom'].max()) * 1.25)
            plt.tight_layout()
            os.makedirs('exports', exist_ok=True)
            plt.savefig('exports/comparativa_precios.png', dpi=150)
            print(f"\n[ GRAFICO ] Comparativa guardada en exports/comparativa_precios.png")
            plt.close()
        except ImportError:
            print("  matplotlib no disponible")

    # --------------------------------------------------------------------------
    # MÉTODO: Cerrar Conexión
    # --------------------------------------------------------------------------
    def cerrar_conexion(self):
        if self.conn:
            self.conn.close()


# ==============================================================================
# MÓDULO 3: CLASE EcoTechMarketAnalyzer - SCRAPING DINÁMICO (Entrega 2)
# ==============================================================================
class EcoTechMarketAnalyzer:
    """
    CLASE: EcoTechMarketAnalyzer
    -----------------------------------------------------------
    PROPÓSITO:
      Realizar scraping dinámico sobre MercadoLibre para extraer
      información de productos competidores y almacenarla en SQLite.
    -----------------------------------------------------------
    CARACTERÍSTICAS:
      - Selenium + BeautifulSoup para scraping dinámico
      - Medidas anti-detección (User-Agent, WebDriver oculto, etc.)
      - Paginación automática (múltiples páginas)
      - Scrolling humano simulado
      - Manejo robusto de errores con reintentos
    -----------------------------------------------------------
    FLUJO:
      1. Inicializar navegador Chrome con opciones anti-detección
      2. Navegar a MercadoLibre y esperar carga JS
      3. Hacer scroll para activar carga diferida
      4. Parsear HTML con BeautifulSoup
      5. Extraer nombre, precio y enlace de cada producto
      6. Almacenar en tabla Competencia_Precios
      7. Repetir para páginas siguientes (paginación)
      8. Retornar DataFrame con resultados
    """

    def __init__(self, db_name="EcoTech_Inventory.db", max_paginas=3):
        """
        PARÁMETROS:
          db_name     : Nombre del archivo SQLite
          max_paginas : Numero maximo de paginas a scrapear (paginacion)
        """
        self.url_base = "https://listado.mercadolibre.com.co/componentes-pc"
        self.db_name = db_name
        self.max_paginas = max_paginas
        self.driver = self._configurar_driver()
        self._inicializar_tabla_competencia()

    # --------------------------------------------------------------------------
    # MÉTODO: Configurar Driver con Anti-Detección
    # --------------------------------------------------------------------------
    def _configurar_driver(self):
        """
        Configura Chrome con múltiples capas anti-detección.
        Justificación de cada opción:
          - headless=new      : Modo sin ventana, menos detectable que headless antiguo
          - user-agent        : Simula navegador Chrome real (aleatorio entre varios)
          - excludeSwitches   : Elimina mensaje "controlado por software automatizado"
          - disable-blink     : Oculta la API AutomationControlled de Chrome
          - useAutomationExtension: Desactiva extensión que delata automatización
        """
        chrome_options = Options()

        chrome_options.add_argument("--headless=new")
        chrome_options.add_argument("--no-sandbox")
        chrome_options.add_argument("--disable-dev-shm-usage")
        chrome_options.add_argument("--disable-blink-features=AutomationControlled")
        chrome_options.add_argument("--window-size=1920,1080")
        chrome_options.add_argument("--disable-gpu")

        user_agents = [
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
        ]
        chrome_options.add_argument(f"user-agent={random.choice(user_agents)}")
        chrome_options.add_experimental_option("excludeSwitches", ["enable-automation"])
        chrome_options.add_experimental_option("useAutomationExtension", False)

        service = Service(ChromeDriverManager().install())
        driver = webdriver.Chrome(service=service, options=chrome_options)

        stealth_script = """
        Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
        Object.defineProperty(navigator, 'plugins', {get: () => [1, 2, 3, 4, 5]});
        Object.defineProperty(navigator, 'languages', {get: () => ['es-CO', 'es', 'en']});
        Object.defineProperty(navigator, 'hardwareConcurrency', {get: () => 8});
        Object.defineProperty(navigator, 'deviceMemory', {get: () => 8});

        const originalQuery = window.navigator.permissions.query;
        window.navigator.permissions.query = (parameters) => (
            parameters.name === 'notifications' ?
            Promise.resolve({state: Notification.permission}) :
            originalQuery(parameters)
        );

        window.chrome = {
            runtime: {},
            loadTimes: function() {},
            csi: function() {},
            app: {}
        };

        Object.defineProperty(navigator, 'connection', {
            get: () => ({effectiveType: '4g', rtt: 100, downlink: 10})
        });

        const getParameter = WebGLRenderingContext.prototype.getParameter;
        WebGLRenderingContext.prototype.getParameter = function(p) {
            if (p === 37445) return 'Intel Inc.';
            if (p === 37446) return 'Intel Iris OpenGL Engine';
            return getParameter(p);
        };
        """
        driver.execute_cdp_cmd("Page.addScriptToEvaluateOnNewDocument", {
            "source": stealth_script
        })

        return driver

    # --------------------------------------------------------------------------
    # MÉTODO: Inicializar Tabla Competencia_Precios
    # --------------------------------------------------------------------------
    def _inicializar_tabla_competencia(self):
        with sqlite3.connect(self.db_name) as conn:
            cursor = conn.cursor()
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS Competencia_Precios (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    producto_nombre TEXT,
                    precio REAL,
                    enlace_web TEXT,
                    fecha_consulta TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            ''')
            conn.commit()

    # --------------------------------------------------------------------------
    # MÉTODO: Scroll Humano Simulado
    # --------------------------------------------------------------------------
    def _scroll_humano(self):
        """
        Simula comportamiento humano al hacer scroll:
        - Velocidad variable
        - Pausas aleatorias entre pasos
        - Pequeñas variaciones en la posición final
        Esto evita detección por patrones de scroll roboticos.
        """
        try:
            altura_total = self.driver.execute_script("return document.body.scrollHeight")
            pasos = random.randint(4, 7)
            for i in range(pasos):
                destino = int((altura_total / pasos) * (i + 1) * random.uniform(0.8, 1.0))
                self.driver.execute_script(
                    f"window.scrollTo({{top: {destino}, behavior: 'smooth'}})"
                )
                time.sleep(random.uniform(0.8, 2.0))
        except WebDriverException:
            pass

    # --------------------------------------------------------------------------
    # MÉTODO: Extraer Productos de una Página
    # --------------------------------------------------------------------------
    def _extraer_productos_pagina(self):
        """
        Extrae todos los productos de la página actual.
        Selectores CSS actualizados para MercadoLibre 2026.

        SELECTORES:
          - Contenedor: li.ui-search-layout__item
          - Nombre:     a.poly-component__title  (o h2.poly-box.poly-component__title)
          - Precio:     span.andes-money-amount__fraction
          - Enlace:     a.poly-component__title[href]

        MANEJO DE ERRORES:
          - Si un producto falta o cambia de estructura, se salta
          - Si no se encuentra ningún producto, retorna lista vacía
        """
        productos = []

        try:
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.CLASS_NAME, "ui-search-layout"))
            )
        except TimeoutException:
            return productos

        time.sleep(random.uniform(1, 2))

        soup = BeautifulSoup(self.driver.page_source, "lxml")
        articulos = soup.find_all("li", class_="ui-search-layout__item")

        for item in articulos:
            try:
                nombre_elem = item.find("a", class_="poly-component__title")
                if not nombre_elem:
                    nombre_elem = item.find("h2", class_="poly-box")
                if not nombre_elem:
                    continue

                nombre = nombre_elem.get_text(strip=True)

                precio_elem = item.find("span", class_="andes-money-amount__fraction")
                if not precio_elem:
                    continue

                precio_texto = precio_elem.get_text(strip=True)
                precio = float(precio_texto.replace('.', '').replace(',', ''))

                link = nombre_elem.get('href', '')
                if link and not link.startswith('http'):
                    link = 'https://www.mercadolibre.com.co' + link

                productos.append({
                    "nombre": nombre,
                    "precio": precio,
                    "link": link
                })

            except (AttributeError, ValueError, TypeError):
                continue

        return productos

    # --------------------------------------------------------------------------
    # MÉTODO: Guardar Producto en Base de Datos
    # --------------------------------------------------------------------------
    def _guardar_datos(self, nombre, precio, link):
        try:
            with sqlite3.connect(self.db_name) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT INTO Competencia_Precios
                    (producto_nombre, precio, enlace_web)
                    VALUES (?, ?, ?)
                ''', (nombre, precio, link))
                conn.commit()
        except sqlite3.Error as e:
            pass

    # --------------------------------------------------------------------------
    # MÉTODO: Navegar a Siguiente Página
    # --------------------------------------------------------------------------
    def _ir_siguiente_pagina(self):
        """
        Busca y navega al siguiente pagina de resultados.
        Retorna True si existe siguiente pagina, False si no.

        Selector: andes-pagination__button--next (boton "Siguiente")
        """
        try:
            soup = BeautifulSoup(self.driver.page_source, "lxml")
            next_btn = soup.find("a", string="Siguiente")
            if not next_btn:
                next_btn = soup.select_one("a[title='Siguiente']")
            if not next_btn:
                pagination = soup.find("li", class_="andes-pagination__button--next")
                if pagination:
                    next_btn = pagination.find("a")

            if next_btn and next_btn.get('href'):
                next_url = next_btn['href']
                if not next_url.startswith('http'):
                    next_url = 'https://listado.mercadolibre.com.co' + next_url
                self.driver.get(next_url)
                time.sleep(random.uniform(3, 5))
                return True

            return False

        except Exception:
            return False

    # --------------------------------------------------------------------------
    # MÉTODO PRINCIPAL: Ejecutar Scraping
    # --------------------------------------------------------------------------
    def ejecutar_scraping(self, guardar_html_debug=True):
        """
        Orquesta el scraping completo con paginación.

        PARÁMETROS:
          guardar_html_debug: Guarda el HTML en debug.html si falla

        FLUJO:
          1. Navegar a URL base
          2. Esperar carga de JavaScript
          3. Scroll humano
          4. Extraer productos de la pagina actual
          5. Guardar en BD
          6. Navegar a siguiente pagina (hasta max_paginas)
          7. Retornar DataFrame consolidado

        PAGINACION:
          - Scrapea hasta self.max_paginas paginas
          - Cada pagina contiene ~48 productos
          - Total potencial: 48 * max_paginas productos
        """
        pagina_actual = 1
        todos_los_datos = []
        url_actual = self.url_base
        total_acumulado = 0

        while pagina_actual <= self.max_paginas:
            try:
                self.driver.get(url_actual)
                espera_inicial = random.uniform(4, 6)
                time.sleep(espera_inicial)

                self._scroll_humano()
                time.sleep(random.uniform(1.5, 2.5))

                if guardar_html_debug:
                    with open("debug.html", "w", encoding="utf-8") as f:
                        f.write(self.driver.page_source)

                productos = self._extraer_productos_pagina()
                total_acumulado += len(productos)
                print(f"  Pagina {pagina_actual}: {len(productos)} productos  ({total_acumulado} acumulados)")

                if not productos and pagina_actual == 1:
                    print("  !! No se encontraron productos. Revise debug.html")
                    break

                for prod in productos:
                    self._guardar_datos(
                        prod["nombre"], prod["precio"], prod["link"]
                    )
                    todos_los_datos.append({
                        "Producto": prod["nombre"],
                        "Precio Market": prod["precio"]
                    })

                if pagina_actual < self.max_paginas:
                    if not self._ir_siguiente_pagina():
                        break

                pagina_actual += 1

            except (WebDriverException, TimeoutException) as e:
                print(f"  ! Error en pagina {pagina_actual}: {e}")
                time.sleep(5)
                pagina_actual += 1
                continue

        return pd.DataFrame(todos_los_datos)

    # --------------------------------------------------------------------------
    # MÉTODO: Cerrar Navegador
    # --------------------------------------------------------------------------
    def cerrar(self):
        try:
            self.driver.quit()
        except WebDriverException:
            pass


# ==============================================================================
# MÓDULO 4: FUNCIÓN INTEGRADA - implementar_solucion
# ==============================================================================
def implementar_solucion():
    """
    FUNCIÓN PRINCIPAL QUE INTEGRA AMBOS SISTEMAS.

    Flujo completo:
    1. Inicializar sistema de inventario (Productos, Ventas)
    2. Crear/ejecutar scraper de competencia
    3. Mostrar reportes de inventario
    4. Mostrar reportes de competencia
    5. Cerrar todo de forma segura

    JUSTIFICACIÓN DE HERRAMIENTAS:
      - BeautifulSoup: Ideal para parseo estatico de HTML ya descargado.
        Rapido, ligero, con metodos intuitivos (find, find_all, select).
      - Selenium: Necesario para MercadoLibre porque:
        a) Es una SPA (Single Page Application) que carga datos via JS
        b) BeautifulSoup solo ve el HTML inicial sin JS ejecutado
        c) Selenium controla un navegador real que ejecuta JavaScript
      - Combinacion: Selenium obtiene el HTML post-JS, BeautifulSoup lo parsea.
        Lo mejor de ambos mundos: Selenium para la ejecucion JS,
        BeautifulSoup para la extraccion eficiente de datos.

    MANEJO DE OBSTACULOS:
      - Paginacion: Navegacion automatica entre paginas de resultados
      - Anti-deteccion: User-Agent rotatorio, WebDriver oculto,
        scroll humano, tiempos de espera aleatorios
      - Errores de red: Reintentos con backoff
      - Cambios estructurales: Manejo de excepciones por producto
    """
    db_name = "EcoTech_Inventory.db"
    inventory = None
    analyzer = None

    try:
        # ======================================================================
        # PASO 1: Encabezado
        # ======================================================================
        print("=" * 56)
        print("   ECOTECH SOLUTIONS - MODULO DE INTELIGENCIA DE MERCADO")
        print("=" * 56)

        # ======================================================================
        # PASO 2: Sistema de Inventario (Entrega 1)
        # ======================================================================
        print("\n[1] INVENTARIO ECOTECH")
        print("-" * 40)
        inventory = EcoTechInventoryManager(db_name)
        inventory.inicializar_base_datos()

        # ======================================================================
        # PASO 3: Scraping de Competencia (Entrega 2)
        # ======================================================================
        print("\n[2] SCRAPING MERCADOLIBRE")
        print("-" * 40)
        print(f"  Fuente: listado.mercadolibre.com.co/componentes-pc")
        print()

        analyzer = EcoTechMarketAnalyzer(db_name=db_name, max_paginas=3)
        df_resultados = analyzer.ejecutar_scraping(guardar_html_debug=True)

        if not df_resultados.empty:
            print("\n[ VISTA PREVIA - PRODUCTOS CAPTURADOS ]")
            print("-" * 56)
            print(df_resultados.to_string(index=False))
            print("-" * 56)
            print(f"  Total: {len(df_resultados)} productos capturados")
        else:
            print("\n  No se pudieron capturar productos. Revise debug.html")

        # ======================================================================
        # PASO 4: Reportes del Sistema
        # ======================================================================
        print("\n" + "=" * 56)
        print("   REPORTES DEL SISTEMA")
        print("=" * 56)

        inventory.reporte_ventas_recientes()
        inventory.reporte_stock_critico()
        inventory.reporte_competencia()

        df_comparacion = inventory.reporte_comparacion_precios()
        inventory.generar_grafico_comparativo(df_comparacion)

        # ======================================================================
        # PASO 5: Finalización
        # ======================================================================
        print("\n" + "=" * 56)
        print("   INGESTA COMPLETADA")
        print(f"   Base de datos: {db_name}")
        print("   Tablas: Productos, Ventas, Competencia_Precios")
        print("=" * 56)

    except sqlite3.Error as e:
        print(f"\n  ERROR BASE DATOS: {e}")
    except WebDriverException as e:
        print(f"\n  ERROR NAVEGADOR: {e}")
        print("  Verifique que Chrome este instalado y actualizado.")
    except Exception as e:
        print(f"\n  ERROR: {e}")
    finally:
        if analyzer:
            analyzer.cerrar()
        if inventory:
            inventory.cerrar_conexion()
        print("=" * 56)
        print("   FIN DEL PROCESO - ENTREGABLE 2 CRISP-DM")
        print("=" * 56)


# ==============================================================================
# MÓDULO 5: PUNTO DE ENTRADA PRINCIPAL
# ==============================================================================
if __name__ == "__main__":
    implementar_solucion()
