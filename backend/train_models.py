"""CLI script to run offline synthetic dataset generation, training, and evaluation."""

from pathlib import Path

from app.config.settings import get_settings
from app.ml.data_generator.upi_simulator import SimulationConfig, SyntheticUPISimulator
from app.ml.training.train_pipeline import run_training_pipeline


def main() -> None:
    settings = get_settings()
    cfg = SimulationConfig(
        num_accounts=600,
        num_transactions=5500,
        mule_percentage=0.11,
        num_fraud_rings=5,
        avg_amount=8500.0,
        simulation_days=21,
        seed=42,
    )
    sim = SyntheticUPISimulator(cfg)
    acc_df, tx_df = sim.generate()
    sim.export_to_csv(acc_df, tx_df, settings.data_export_dir)
    report = run_training_pipeline(
        artifacts_dir=settings.model_artifacts_dir,
        sim_config=cfg,
        accounts_df=acc_df,
        transactions_df=tx_df,
    )
    print("Training complete. Evaluation report saved to:", Path(settings.model_artifacts_dir) / "evaluation_report.json")
    for name, metrics in report["models"].items():
        print(
            f"  {name:20s} | Precision={metrics['precision']:.3f} | Recall={metrics['recall']:.3f} "
            f"| F1={metrics['f1_score']:.3f} | PR-AUC={metrics['pr_auc']:.3f} | FPR={metrics['false_positive_rate']:.3f}"
        )


if __name__ == "__main__":
    main()
