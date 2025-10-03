import pandas as pd

# Create sample parts data
parts_data = {
    'Part ID': ['P001', 'P002', 'P003', 'P004', 'P005'],
    'Length (mm)': [600, 800, 500, 700, 450],
    'Width (mm)': [400, 300, 250, 350, 200],
    'Quantity': [1, 1, 2, 1, 1],
    'Material': ['SF-18MR-SF', '2614 SF-18MR-2614 SF', 'SF-18BWR-SF', '2614 SF-18HDHMR-2614 SF', 'SF-18MR-SF'],
    'Grain Sensitive': [0, 1, 0, 1, 0]
}

# Create sample core materials data
core_data = {
    'Core Name': ['18MR', '18BWR', '18HDHMR'],
    'Standard Length (mm)': [2440, 2440, 2440],
    'Standard Width (mm)': [1220, 1220, 1220],
    'Thickness (mm)': [18, 18, 18],
    'Price per SqM': [850, 950, 1050],
    'Grade Level': [1, 2, 3]
}

# Create sample laminates data
laminate_data = {
    'Laminate Name': ['SF', '2614 SF'],
    'Price per SqM': [120, 150]
}

# Create Excel files
with pd.ExcelWriter('Sample_Parts.xlsx', engine='openpyxl') as writer:
    pd.DataFrame(parts_data).to_excel(writer, index=False, sheet_name='Parts')

with pd.ExcelWriter('Sample_Core_Materials.xlsx', engine='openpyxl') as writer:
    pd.DataFrame(core_data).to_excel(writer, index=False, sheet_name='Core Materials')

with pd.ExcelWriter('Sample_Laminates.xlsx', engine='openpyxl') as writer:
    pd.DataFrame(laminate_data).to_excel(writer, index=False, sheet_name='Laminates')

print("Excel sample files created successfully!")