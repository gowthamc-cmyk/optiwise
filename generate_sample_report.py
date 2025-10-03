#!/usr/bin/env python3
"""
Generate a sample Excel report to show current format.
"""

def generate_sample_report():
    """Generate sample report with current data."""
    try:
        from parsers_csv_standalone import load_parts_data, load_core_materials_config, load_laminates_config, filter_parts_with_known_materials
        from optimization_unified import run_unified_optimization
        from excel_generator_fixed import create_excel_report_robust
        import tempfile
        import os
        
        # Use real sample data
        parts_content = """Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
P001,600,300,1,5193 SD_18MR_5193 SD,1
P002,700,400,2,5193 SD_18MR_5193 SD,0
P003,800,350,1,5193 SD_18MR_5193 SD,1"""
        
        core_content = """Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level
18MR,18,900,2500,1250,2"""
        
        laminate_content = """Name,Price per SqM
5193 SD,125"""
        
        # Write test files
        parts_file = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
        parts_file.write(parts_content)
        parts_file.close()
        
        core_file = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
        core_file.write(core_content)
        core_file.close()
        
        laminate_file = tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False)
        laminate_file.write(laminate_content)
        laminate_file.close()
        
        try:
            # Load and process data
            parts_list, _ = load_parts_data(parts_file.name)
            core_db, _ = load_core_materials_config(core_file.name)
            laminate_db, _ = load_laminates_config(laminate_file.name)
            
            filtered_parts, _ = filter_parts_with_known_materials(parts_list, core_db, laminate_db)
            
            # Run optimization
            boards, unplaced_parts, upgrade_summary, initial_cost, final_cost = run_unified_optimization(
                filtered_parts, core_db, laminate_db, '18MR', 4.4, 'fast'
            )
            
            # Generate Excel report
            excel_data = create_excel_report_robust(
                boards, unplaced_parts, upgrade_summary,
                initial_cost, final_cost, 'SAMPLE_ORDER',
                core_db, laminate_db
            )
            
            # Save sample report
            with open('sample_current_format.xlsx', 'wb') as f:
                f.write(excel_data)
            
            print(f"Sample report generated: sample_current_format.xlsx ({len(excel_data)} bytes)")
            print(f"Report contains {len(boards)} boards, {len(unplaced_parts)} unplaced parts")
            print("Please download this file to see the current format and tell me what changes you need.")
            
            return True
            
        finally:
            os.unlink(parts_file.name)
            os.unlink(core_file.name)
            os.unlink(laminate_file.name)
            
    except Exception as e:
        print(f"Failed to generate sample report: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    generate_sample_report()