"""Tests for synthetic UPI transaction generator (Phase 1)."""

from pathlib import Path
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database.session import Base
from app.ml.data_generator.upi_simulator import SimulationConfig, SyntheticUPISimulator
from app.models.entities import Account, Transaction


def test_simulator_reproducibility_and_scenarios(tmp_path: Path):
    cfg = SimulationConfig(
        num_accounts=120,
        num_transactions=900,
        mule_percentage=0.12,
        num_fraud_rings=3,
        avg_amount=6000.0,
        simulation_days=14,
        seed=123,
    )
    sim1 = SyntheticUPISimulator(cfg)
    acc1, tx1 = sim1.generate()

    sim2 = SyntheticUPISimulator(cfg)
    acc2, tx2 = sim2.generate()

    assert len(acc1) == 120
    assert len(tx1) >= 900
    assert acc1["account_id"].is_unique
    assert tx1["transaction_id"].is_unique
    assert acc1.equals(acc2)
    assert tx1.equals(tx2)

    scenarios = set(acc1["ground_truth_scenario"].unique())
    assert "normal" in scenarios
    assert "normal_merchant" in scenarios
    assert "coordinated_ring" in scenarios
    assert acc1["ground_truth_is_mule"].sum() >= 10

    acc_csv, tx_csv = sim1.export_to_csv(acc1, tx1, tmp_path)
    assert acc_csv.exists()
    assert tx_csv.exists()


def test_simulator_db_persistence(tmp_path: Path):
    db_path = tmp_path / "test_sim.db"
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)

    cfg = SimulationConfig(num_accounts=60, num_transactions=300, mule_percentage=0.15, num_fraud_rings=2, seed=7)
    sim = SyntheticUPISimulator(cfg)
    acc_df, tx_df = sim.generate()

    with Session() as db:
        inserted_acc, inserted_tx = sim.save_to_db(db, acc_df, tx_df)
        assert inserted_acc == len(acc_df)
        assert inserted_tx == len(tx_df)
        assert db.query(Account).count() == len(acc_df)
        assert db.query(Transaction).count() == len(tx_df)
