import json
import uuid
from datetime import datetime, timezone
from typing import Dict, List, Optional, Tuple

import redis
from redis.exceptions import RedisError

from config import Config


class BibliotecaStorageError(Exception):
    """Error personalizado para fallos de conexión o almacenamiento en KeyDB."""


class BibliotecaStorage:
    """Capa de acceso a datos para gestionar libros en KeyDB usando redis-py."""

    def __init__(self, client: Optional[redis.Redis] = None) -> None:
        self.prefix = Config.KEYDB_PREFIX
        self.client = client if client is not None else self._crear_cliente()

    def _crear_cliente(self) -> redis.Redis:
        if Config.KEYDB_URL:
            return redis.from_url(
                Config.KEYDB_URL,
                decode_responses=True,
                socket_connect_timeout=Config.KEYDB_TIMEOUT,
                socket_timeout=Config.KEYDB_TIMEOUT,
            )

        return redis.Redis(
            host=Config.KEYDB_HOST,
            port=Config.KEYDB_PORT,
            db=Config.KEYDB_DB,
            password=Config.KEYDB_PASSWORD,
            decode_responses=True,
            socket_connect_timeout=Config.KEYDB_TIMEOUT,
            socket_timeout=Config.KEYDB_TIMEOUT,
        )

    def _clave(self, libro_id: str) -> str:
        return f"{self.prefix}:{libro_id}"

    @staticmethod
    def validar_datos(
        titulo: str,
        autor: str,
        genero: str,
        estado: str,
    ) -> Tuple[Optional[Dict[str, str]], List[str]]:
        """Valida y normaliza los campos enviados desde las plantillas."""
        errores: List[str] = []

        titulo_limpio = (titulo or "").strip()
        autor_limpio = (autor or "").strip()
        genero_limpio = (genero or "").strip()
        estado_limpio = (estado or "").strip()

        if not titulo_limpio:
            errores.append("El título es obligatorio.")
        elif len(titulo_limpio) > 150:
            errores.append("El título no puede superar los 150 caracteres.")

        if not autor_limpio:
            errores.append("El autor es obligatorio.")
        elif len(autor_limpio) > 120:
            errores.append("El autor no puede superar los 120 caracteres.")

        if not genero_limpio:
            errores.append("El género es obligatorio.")
        elif len(genero_limpio) > 80:
            errores.append("El género no puede superar los 80 caracteres.")

        if estado_limpio not in Config.ESTADOS_LECTURA:
            errores.append(
                f"El estado de lectura debe ser uno de: {', '.join(Config.ESTADOS_LECTURA)}."
            )

        if errores:
            return None, errores

        return {
            "titulo": titulo_limpio,
            "autor": autor_limpio,
            "genero": genero_limpio,
            "estado": estado_limpio,
        }, []

    def listar_libros(self) -> List[Dict[str, str]]:
        """Devuelve todos los libros almacenados en KeyDB ordenados alfabéticamente."""
        try:
            claves = list(self.client.scan_iter(match=f"{self.prefix}:*"))
            if not claves:
                return []

            valores = self.client.mget(claves)
            libros: List[Dict[str, str]] = []
            for valor in valores:
                if not valor:
                    continue
                try:
                    libro = json.loads(valor)
                    if isinstance(libro, dict) and "id" in libro:
                        libros.append(libro)
                except json.JSONDecodeError:
                    continue

            libros.sort(key=lambda item: item.get("titulo", "").lower())
            return libros
        except RedisError as exc:
            raise BibliotecaStorageError(
                "Error al consultar el listado de libros en KeyDB."
            ) from exc

    def obtener_libro(self, libro_id: str) -> Optional[Dict[str, str]]:
        """Obtiene un libro por su ID único."""
        try:
            raw = self.client.get(self._clave(libro_id))
            if not raw:
                return None
            return json.loads(raw)
        except (RedisError, json.JSONDecodeError) as exc:
            raise BibliotecaStorageError(
                "Error al recuperar el libro desde KeyDB."
            ) from exc

    def existe_duplicado(
        self,
        titulo: str,
        autor: str,
        excluir_id: Optional[str] = None,
    ) -> bool:
        """Comprueba si ya existe un libro con el mismo título y autor."""
        titulo_norm = titulo.strip().lower()
        autor_norm = autor.strip().lower()

        for libro in self.listar_libros():
            if excluir_id and libro.get("id") == excluir_id:
                continue
            if (
                libro.get("titulo", "").strip().lower() == titulo_norm
                and libro.get("autor", "").strip().lower() == autor_norm
            ):
                return True
        return False

    def agregar_libro(
        self,
        titulo: str,
        autor: str,
        genero: str,
        estado: str,
    ) -> Dict[str, str]:
        """Crea un nuevo libro con clave única libro:<uuid> en KeyDB."""
        libro_id = str(uuid.uuid4())
        ahora = datetime.now(timezone.utc).isoformat()
        libro = {
            "id": libro_id,
            "titulo": titulo,
            "autor": autor,
            "genero": genero,
            "estado": estado,
            "creado_en": ahora,
            "actualizado_en": ahora,
        }

        try:
            self.client.set(self._clave(libro_id), json.dumps(libro, ensure_ascii=False))
            return libro
        except RedisError as exc:
            raise BibliotecaStorageError(
                "No se pudo guardar el libro en KeyDB."
            ) from exc

    def actualizar_libro(
        self,
        libro_id: str,
        titulo: str,
        autor: str,
        genero: str,
        estado: str,
    ) -> Optional[Dict[str, str]]:
        """Actualiza los datos de un libro existente en KeyDB."""
        existente = self.obtener_libro(libro_id)
        if not existente:
            return None

        existente.update(
            {
                "titulo": titulo,
                "autor": autor,
                "genero": genero,
                "estado": estado,
                "actualizado_en": datetime.now(timezone.utc).isoformat(),
            }
        )

        try:
            self.client.set(
                self._clave(libro_id),
                json.dumps(existente, ensure_ascii=False),
            )
            return existente
        except RedisError as exc:
            raise BibliotecaStorageError(
                "No se pudo actualizar el libro en KeyDB."
            ) from exc

    def eliminar_libro(self, libro_id: str) -> bool:
        """Elimina un libro de KeyDB por su ID. Devuelve True si existía."""
        try:
            eliminados = self.client.delete(self._clave(libro_id))
            return eliminados > 0
        except RedisError as exc:
            raise BibliotecaStorageError(
                "No se pudo eliminar el libro en KeyDB."
            ) from exc

    def buscar_libros(
        self,
        termino: str = "",
        campo: str = "todos",
        estado: str = "todos",
    ) -> List[Dict[str, str]]:
        """Filtra libros por título, autor, género y/o estado de lectura."""
        libros = self.listar_libros()
        consulta = (termino or "").strip().lower()
        campo_norm = (campo or "todos").strip().lower()
        estado_norm = (estado or "todos").strip()

        campos_validos = {"titulo", "autor", "genero"}
        resultados: List[Dict[str, str]] = []

        for libro in libros:
            if estado_norm and estado_norm.lower() != "todos":
                if libro.get("estado", "") != estado_norm:
                    continue

            if consulta:
                if campo_norm in campos_validos:
                    coincide = consulta in libro.get(campo_norm, "").lower()
                else:
                    coincide = (
                        consulta in libro.get("titulo", "").lower()
                        or consulta in libro.get("autor", "").lower()
                        or consulta in libro.get("genero", "").lower()
                    )
                if not coincide:
                    continue

            resultados.append(libro)

        return resultados

    @staticmethod
    def calcular_resumen(libros: List[Dict[str, str]]) -> Dict[str, int]:
        """Calcula conteos rápidos por estado de lectura."""
        resumen = {
            "total": len(libros),
            "leidos": 0,
            "leyendo": 0,
            "pendientes": 0,
        }
        for libro in libros:
            estado = libro.get("estado", "")
            if estado == "Leído":
                resumen["leidos"] += 1
            elif estado == "Leyendo":
                resumen["leyendo"] += 1
            elif estado == "Pendiente":
                resumen["pendientes"] += 1
        return resumen
