class SbgError(Exception):
    """Expected failure with a code for the property inspector to translate."""

    def __init__(self, code: str, detail: str = ""):
        self.code = code
        super().__init__(detail or code)
