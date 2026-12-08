from tnsr_org.application.interfaces import DataSource, UnitOfWork
from tnsr_org.domain.errors import (
    EmployeeNotFoundError,
    InvalidEmployeeIdError,
)
from tnsr_org.domain.models import Employee, ImportResult
from tnsr_org.domain.validation import (
    NODE_ID_RANGE,
    is_node_id,
    validate_snapshot,
)


class OfficeStaffService:
    """Import organization snapshots and look up office employees."""

    def __init__(self, unit_of_work: UnitOfWork) -> None:
        """Accept the unit of work used for application transactions."""
        self._unit_of_work = unit_of_work

    def import_snapshot(self, source: DataSource) -> ImportResult:
        """Validate before opening a transaction and return after commit."""
        nodes = validate_snapshot(source.load_nodes())
        with self._unit_of_work.transaction() as repository:
            return repository.sync_snapshot(nodes)

    def list_office_employees(self, employee_id: int) -> list[Employee]:
        """Return office employees in ID order or raise a lookup error."""
        if not is_node_id(employee_id):
            raise InvalidEmployeeIdError(
                f"Employee ID must be an integer {NODE_ID_RANGE}"
            )

        with self._unit_of_work.transaction() as repository:
            employees = repository.list_office_employees(employee_id)
        if not employees:
            raise EmployeeNotFoundError(
                f"No employee with an office was found for ID {employee_id}"
            )
        return employees
