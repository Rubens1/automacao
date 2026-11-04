import json
from datetime import datetime, timezone

from app import db


## Modulo de clientes
class Client(db.Model):
    __tablename__ = "clients"

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, nullable=True)
    full_name = db.Column(db.String(150), nullable=False)
    age = db.Column(db.Integer)
    trail = db.Column(db.String(40))
    updated_at = db.Column(db.DateTime(timezone=True))
    is_active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())
    purchases = db.relationship(
        "Purchase",
        back_populates="client",
        cascade="all, delete-orphan",
    )


db.Index("uq_clients_source_id", Client.source_id, unique=True)


## Modulo de compras
class Purchase(db.Model):
    __tablename__ = "purchases"

    id = db.Column(db.Integer, primary_key=True)
    source_id = db.Column(db.Integer, nullable=False, unique=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False, index=True)
    total = db.Column(db.Float, nullable=False)
    quantity = db.Column(db.Integer, nullable=False)
    updated_at = db.Column(db.DateTime(timezone=True), nullable=False)
    client = db.relationship("Client", back_populates="purchases")


## Modulo de histórico de simulação
class SimulationHistory(db.Model):
    __tablename__ = "simulation_history"

    id = db.Column(db.Integer, primary_key=True)
    client_name = db.Column(db.String(150), nullable=False)
    trail = db.Column(db.String(40), nullable=False)
    message = db.Column(db.Text, nullable=False)
    simulated_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
    request_snapshot = db.Column(db.Text)

    def to_dict(self):
        simulated_at = self.simulated_at
        if simulated_at.tzinfo is None:
            simulated_at = simulated_at.replace(tzinfo=timezone.utc)

        return {
            "id": self.id,
            "client_name": self.client_name,
            "trail": self.trail,
            "message": self.message,
            "simulated_at": simulated_at.isoformat(),
            "status": "simulated",
            "request": json.loads(self.request_snapshot) if self.request_snapshot else None,
        }


## Modulo de simulação agendada
class ScheduledSimulation(db.Model):
    __tablename__ = "scheduled_simulations"
    __table_args__ = (
        db.UniqueConstraint("client_id", "cycle_key", name="uq_scheduled_client_cycle"),
    )

    id = db.Column(db.Integer, primary_key=True)
    client_id = db.Column(db.Integer, db.ForeignKey("clients.id"), nullable=False)
    cycle_key = db.Column(db.String(10), nullable=False)
    simulation_history_id = db.Column(
        db.Integer,
        db.ForeignKey("simulation_history.id"),
        nullable=False,
        unique=True,
    )
    created_at = db.Column(
        db.DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )