"""
Simple debug script to understand material upgrade detection by examining
the actual data structure from optimization results.
"""

def debug_excel_upgrade_logic():
    """Test the Excel upgrade detection logic with sample data."""
    print("=== EXCEL UPGRADE LOGIC DEBUG ===")
    
    # Simulate what happens in the Excel generator
    class MockPart:
        def __init__(self, part_id, material_string):
            self.id = part_id
            self.material_details = MockMaterialDetails(material_string)
    
    class MockBoard:
        def __init__(self, board_material):
            self.material_type = board_material
            self.material_details = MockMaterialDetails(board_material)
    
    class MockMaterialDetails:
        def __init__(self, material_string):
            self.full_material_string = material_string
            # Extract core from material string (e.g., "5193 SD_18MR_5193 SD" -> "18MR")
            if '_' in material_string:
                parts = material_string.split('_')
                if len(parts) >= 2:
                    self.core_name = parts[1]
                    self.core_material = parts[1]
                else:
                    self.core_name = material_string
                    self.core_material = material_string
            else:
                self.core_name = material_string
                self.core_material = material_string
    
    # Test cases based on actual optimization data
    test_cases = [
        # Case 1: No upgrade - same material
        {
            "part": MockPart("P001", "5193 SD_18MR_5193 SD"),
            "board": MockBoard("5193 SD_18MR_5193 SD"),
            "expected_upgrade": False
        },
        # Case 2: Upgrade from MR to HDHMR
        {
            "part": MockPart("P002", "5193 SD_18MR_5193 SD"),
            "board": MockBoard("5193 SD_18HDHMR_5193 SD"),
            "expected_upgrade": True
        },
        # Case 3: Upgrade from MDF to HDHMR
        {
            "part": MockPart("P003", "4878 SUD_18MDF_4878 SUD"),
            "board": MockBoard("4878 SUD_18HDHMR_4878 SUD"),
            "expected_upgrade": True
        }
    ]
    
    for i, test_case in enumerate(test_cases, 1):
        print(f"\n--- TEST CASE {i} ---")
        part = test_case["part"]
        board = test_case["board"]
        expected = test_case["expected_upgrade"]
        
        # Apply the Excel logic
        original_material = part.material_details.full_material_string
        board_material_final = board.material_type
        
        print(f"Part original: {original_material}")
        print(f"Board final: {board_material_final}")
        
        # Method 1: Compare full material strings
        material_was_upgraded = False
        upgraded_material = ''
        
        if original_material != 'Unknown' and board_material_final != 'Unknown':
            if original_material != board_material_final:
                material_was_upgraded = True
                upgraded_material = board_material_final
        
        print(f"Method 1 result: Upgraded={material_was_upgraded}, Material={upgraded_material}")
        
        # Method 3: Check core materials
        if not material_was_upgraded:
            original_core = part.material_details.core_name
            board_core = board.material_details.core_name
            
            print(f"Original core: {original_core}, Board core: {board_core}")
            
            if original_core and board_core and original_core != board_core:
                upgrade_patterns = [
                    ('18MR', '18HDHMR'), ('18MDF', '18HDHMR'), ('18BWR', '18HDHMR'),
                    ('18MR', '18BWR'), ('18MDF', '18BWR')
                ]
                for lower, higher in upgrade_patterns:
                    if lower == original_core and higher == board_core:
                        material_was_upgraded = True
                        upgraded_material = board_material_final
                        print(f"Upgrade pattern detected: {lower} -> {higher}")
                        break
        
        print(f"Final result: Upgraded={material_was_upgraded}")
        print(f"Expected: {expected}")
        print(f"Status: {'✓ PASS' if material_was_upgraded == expected else '✗ FAIL'}")

if __name__ == "__main__":
    debug_excel_upgrade_logic()