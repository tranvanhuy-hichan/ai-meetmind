class DomainError(Exception):
    pass


class NotFound(DomainError):
    pass


class PermissionDenied(DomainError):
    pass


class Invalid(DomainError):
    pass
