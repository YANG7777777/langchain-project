from sqlalchemy import Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base


class LeaveApplication(Base):
    __tablename__ = "leave_applications"

    id = Column(Integer, primary_key=True, index=True)

    employee_id = Column(
        Integer, ForeignKey("employees.id", ondelete="CASCADE"), nullable=False, index=True
    )

    employee_name = Column(String(100), nullable=True)

    leave_type = Column(Integer, nullable=False, comment="0-事假 1-病假 2-年假 3-婚假 4-产假 5-其他")

    start_date = Column(DateTime(timezone=True), nullable=False)

    end_date = Column(DateTime(timezone=True), nullable=False)

    reason = Column(String(500), nullable=True)

    status = Column(Integer, nullable=True, default=0, index=True, comment="0-待审批 1-已批准 2-已拒绝")

    approver_id = Column(
        Integer, ForeignKey("employees.id", ondelete="SET NULL"), nullable=True, index=True
    )

    approver_name = Column(String(100), nullable=True)

    approved_at = Column(DateTime(timezone=True), nullable=True)

    created_at = Column(DateTime(timezone=True), server_default=func.now())

    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
