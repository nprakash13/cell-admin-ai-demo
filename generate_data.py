import random
import sqlite3
import pandas as pd
from datetime import datetime, timedelta

COMPONENT_TYPES = [
    ("Anode Plate", "AP"),
    ("Cathode Plate", "CP"),
    ("Membrane", "MB"),
    ("Bipolar Frame", "BF"),
    ("Gasket Set", "GS"),
    ("End Flange", "EF"),
    ("Current Collector", "CC"),
    ("Flow Field Mesh", "FF"),
    ("Tie Rod Assembly", "TR"),
    ("Seal Ring", "SR"),
]

SUPPLIER_LOTS = ["LOT-2026-A", "LOT-2026-B", "LOT-2026-C", "LOT-2026-D"]
STACKS = [f"STK-{i:02d}" for i in range(1, 11)]  # 10 stacks, 10 cells each
OPERATORS = ["OP-101", "OP-102", "OP-103", "OP-104", "OP-105"]
FAILURE_MODES = ["None", "Gasket Wear", "Micro-Leak", "Voltage Drift", "Torque Loss"]


def build_dummy_data(db_path="cell_admin_dummy.db", csv_path="cell_admin_dummy.csv"):
    random.seed(42)  # Consistent data every time it runs
    base_date = datetime(2026, 6, 1)
    rows = []

    for c_idx in range(1, 101):
        cell_id = f"C-{1000 + c_idx}"
        parent_stack_id = STACKS[(c_idx - 1) // 10]
        assembly_dt = base_date + timedelta(days=random.randint(0, 180))
        assembly_date = assembly_dt.strftime("%Y-%m-%d")
        operator_id = random.choice(OPERATORS)

        # Assign realistic lifecycle & refurbishment status
        refurb_count = random.choices([0, 1, 2, 3], weights=[55, 25, 12, 8])[0]
        if refurb_count > 0:
            last_refurb = (assembly_dt + timedelta(days=random.randint(20, 120))).strftime("%Y-%m-%d")
        else:
            last_refurb = None

        lifecycle_status = random.choices(
            ["Active", "In Refurbishment", "New", "Quarantined"],
            weights=[70, 15, 10, 5],
        )[0]

        for comp_name, comp_prefix in COMPONENT_TYPES:
            serial_no = f"{comp_prefix}-{cell_id}-{random.randint(100, 999)}"
            supplier_lot = random.choice(SUPPLIER_LOTS)
            revision = random.choice(["Rev-1.0", "Rev-1.1", "Rev-2.0"])

            # Intentionally create a few failed/missing QA checks for audit demos
            leak_test = random.choices(["Pass", "Fail", "Pending"], weights=[88, 7, 5])[0]
            torque_test = random.choices(["Pass", "Fail", "Pending"], weights=[91, 5, 4])[0]
            failure_mode = "None" if leak_test == "Pass" and torque_test == "Pass" else random.choice(FAILURE_MODES[1:])
            record_verified = 1 if (leak_test == "Pass" and torque_test == "Pass") else 0

            qa_signoff = (assembly_dt + timedelta(days=1)).strftime("%Y-%m-%d") if record_verified else None
            warranty_expiry = (assembly_dt + timedelta(days=730)).strftime("%Y-%m-%d")

            rows.append({
                "cell_id": cell_id,
                "parent_stack_id": parent_stack_id,
                "component_type": comp_name,
                "component_serial_no": serial_no,
                "component_revision_ver": revision,
                "supplier_lot_batch_id": supplier_lot,
                "assembly_date": assembly_date,
                "operator_id": operator_id,
                "torque_test_status": torque_test,
                "leak_test_result": leak_test,
                "qa_signoff_date": qa_signoff,
                "lifecycle_status": lifecycle_status,
                "refurbishment_count": refurb_count,
                "last_refurbished_date": last_refurb,
                "failure_mode_code": failure_mode,
                "warranty_expiry_date": warranty_expiry,
                "record_verified_flag": record_verified,
            })

    df = pd.DataFrame(rows)
    df.to_csv(csv_path, index=False)

    with sqlite3.connect(db_path) as conn:
        df.to_sql("cell_components", conn, if_exists="replace", index=False)

    print(f"Created {db_path} and {csv_path} with {len(df)} records (100 cells x 10 components).")


if __name__ == "__main__":
    build_dummy_data()
