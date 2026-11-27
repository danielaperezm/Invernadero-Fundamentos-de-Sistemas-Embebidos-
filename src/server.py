# ## ############################################################
#
# server.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import os
import json
from urllib.parse import urlparse, parse_qs
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import validacion
from control import OperacionNoPermitida

DIRECCION = "0.0.0.0"
PUERTO = 8080

CARPETA_STATIC = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "static"))

TAMANO_MAX_POST = 10000

VENTANAS = (60, 600, 3600, 21600, 86400)

TIPOS_MIME = {
	".html" : "text/html; charset=utf-8",
	".js"   : "application/javascript; charset=utf-8",
	".css"  : "text/css; charset=utf-8",
	".png"  : "image/png",
	".ico"  : "image/x-icon",
}


class WebServer(BaseHTTPRequestHandler):
	controlador = None


	def log_message(self, format, *args):
		pass




	def _responder(self, codigo, contenido, tipo, cache=False):
		self.send_response(codigo)
		self.send_header("Content-Type", tipo)
		self.send_header("Content-Length", str(len(contenido)))
		if cache:
			self.send_header("Cache-Control", "max-age=86400")
		else:
			self.send_header("Cache-Control", "no-store")
		self.end_headers()
		self.wfile.write(contenido)




	def _responder_json(self, codigo, datos):
		texto = json.dumps(datos, ensure_ascii=False)
		self._responder(codigo, texto.encode("utf-8"), "application/json; charset=utf-8")




	def _error(self, codigo, mensaje):
		self._responder_json(codigo, {"error": mensaje})




	def _serve_file(self, nombre):
		ruta = os.path.realpath(os.path.join(CARPETA_STATIC, nombre))
		extension = os.path.splitext(ruta)[1]
		tipo = TIPOS_MIME.get(extension)
		if not ruta.startswith(CARPETA_STATIC + os.sep) or tipo is None or not os.path.isfile(ruta):
			self._error(404, "Archivo no encontrado")
			return
		with open(ruta, "rb") as archivo:
			contenido = archivo.read()
		self._responder(200, contenido, tipo, cache=nombre.endswith(".min.js"))




	def _serve_historial(self, variables):
		try:
			ventana = int(parse_qs(variables).get("ventana", ["600"])[0])
		except ValueError:
			ventana = -1
		if ventana not in VENTANAS:
			permitidos = ", ".join(str(v) for v in VENTANAS)
			self._error(400, "ventana: valores permitidos " + permitidos + " segundos")
			return
		self._responder_json(200, self.controlador.historial(ventana))




	def do_GET(self):
		url = urlparse(self.path)
		if url.path == "/" or url.path == "/index.html":
			self._serve_file("index.html")
		elif url.path.startswith("/static/"):
			self._serve_file(url.path[len("/static/"):])
		elif url.path == "/api/estado":
			self._responder_json(200, self.controlador.obtener_estado())
		elif url.path == "/api/historial":
			self._serve_historial(url.query)
		else:
			self._error(404, "Ruta no encontrada")




	def do_POST(self):
		switcher = {
			"/api/modo"     : self._post_modo,
			"/api/consigna" : self._post_consigna,
			"/api/manual"   : self._post_manual,
			"/api/niveles"  : self._post_niveles,
			"/api/horarios" : self._post_horarios,
		}
		func = switcher.get(urlparse(self.path).path, None)
		if not func:
			self._error(404, "Ruta no encontrada")
			return

		try:
			content_length = int(self.headers.get("Content-Length", 0))
		except ValueError:
			content_length = -1
		if content_length < 1 or content_length > TAMANO_MAX_POST:
			self._error(400, "Cuerpo de la petición vacío o demasiado grande")
			return

		post_data = self.rfile.read(content_length)
		try:
			datos = json.loads(post_data.decode("utf-8"))
		except (UnicodeDecodeError, ValueError):
			self._error(400, "JSON inválido")
			return
		if not isinstance(datos, dict):
			self._error(400, "Se esperaba un objeto JSON")
			return

		try:
			func(datos)
		except ValueError as ex:
			self._error(400, str(ex))
			return
		except OperacionNoPermitida as ex:
			self._error(409, str(ex))
			return
		self._responder_json(200, {"ok": True, "estado": self.controlador.obtener_estado()})




	def _post_modo(self, datos):
		modo = validacion.modo(datos.get("modo"))
		self.controlador.cambiar_modo(modo)




	def _post_consigna(self, datos):
		consigna = validacion.consigna(datos.get("consigna"))
		self.controlador.cambiar_consigna(consigna)




	def _post_manual(self, datos):
		cambios = {}
		if "foco" in datos:
			cambios["foco"] = validacion.entero(datos["foco"], "Foco", 0, 100)
		if "mezcla" in datos:
			cambios["mezcla"] = validacion.entero(datos["mezcla"], "Ventilador de mezcla", 0, 100)
		if "extractor" in datos:
			cambios["extractor"] = validacion.entero(datos["extractor"], "Extractor", 0, 100)
		if "bomba" in datos:
			cambios["bomba"] = validacion.booleano(datos["bomba"], "Bomba")
		if not cambios:
			raise ValueError("No se indicó ningún control (foco, mezcla, extractor o bomba)")
		self.controlador.control_manual(cambios)




	def _post_niveles(self, datos):
		encender, apagar = validacion.niveles(datos.get("nivel_encender"), datos.get("nivel_apagar"))
		self.controlador.cambiar_niveles(encender, apagar)




	def _post_horarios(self, datos):
		tipo = datos.get("tipo")
		if tipo != "temperatura" and tipo != "riego":
			raise ValueError("tipo: debe ser 'temperatura' o 'riego'")

		if datos.get("accion") == "agregar":
			if tipo == "temperatura":
				horario = validacion.horario_temperatura(datos)
			else:
				horario = validacion.horario_riego(datos)
			self.controlador.agregar_horario(tipo, horario)
		elif datos.get("accion") == "borrar":
			indice = validacion.entero(datos.get("indice"), "indice", 0, 1000)
			self.controlador.borrar_horario(tipo, indice)
		else:
			raise ValueError("accion: debe ser 'agregar' o 'borrar'")




def crear_servidor(controlador):
	WebServer.controlador = controlador
	servidor = ThreadingHTTPServer((DIRECCION, PUERTO), WebServer)
	servidor.daemon_threads = True
	return servidor
