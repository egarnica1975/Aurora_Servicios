class ErrorNegocio(Exception):
    """Error de regla de negocio con mensaje en español dirigido a la persona usuaria."""

    def __init__(self, mensaje: str, estado: int = 400, extra: dict | None = None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.estado = estado
        self.extra = extra or {}
