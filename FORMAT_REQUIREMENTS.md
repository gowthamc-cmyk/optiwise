# OptiWise Data Format Requirements

## Overview
OptiWise requires three separate data files in CSV format. Each file must have specific column headers and data types.

## 1. Parts List (Cutlist)

### Required Columns:
- **Part ID**: Unique identifier for each part (text)
- **Length (mm)**: Part length in millimeters (number)
- **Width (mm)**: Part width in millimeters (number)  
- **Quantity**: Number of pieces needed (whole number)
- **Material Type**: Material specification string (text)
- **Grains**: Grain direction sensitivity (0 or 1)

### Material Type Format:
Format: `TopLaminate_CoreMaterial_BottomLaminate`

Examples:
- `2614 SF_18MR_2614 SF` (Standard symmetric laminate)
- `3233 HG_18HDHMR_2614 SF` (Different top/bottom laminates)
- `Oak Veneer_18BWR_Oak Veneer` (Wood veneer)

### Grains Values:
- **0**: Grain-free (part can be rotated 90 degrees)
- **1**: Grain-sensitive (part cannot be rotated)

### Sample Parts Data:
```csv
Part ID,Length (mm),Width (mm),Quantity,Material Type,Grains
P001,600,400,1,3233 HG_18HDHMR_2614 SF,0
P002,800,300,1,2614 SF_18MR_2614 SF,1
P003,500,250,2,362 SUD_18BWR_362 SUD,0
```

## 2. Core Materials

### Required Columns:
- **Name**: Core material name (text)
- **Thickness (mm)**: Thickness in millimeters (number)
- **Price per SqM**: Price per square meter (number)
- **Standard Length (mm)**: Standard board length (number)
- **Standard Width (mm)**: Standard board width (number)
- **Grade Level**: Quality grade for upgrade logic (whole number)

### Grade Level Logic:
- Higher numbers = better quality/more expensive
- Parts can only be upgraded to equal or higher grades
- Example: Grade 1 (MR) → Grade 2 (BWR) → Grade 3 (HDHMR)

### Sample Core Materials Data:
```csv
Name,Thickness (mm),Price per SqM,Standard Length (mm),Standard Width (mm),Grade Level
18MR,18,45.50,2440,1220,1
18BWR,18,52.30,2440,1220,2
18HDHMR,18,67.80,2440,1220,3
```

## 3. Laminates

### Required Columns:
- **Name**: Laminate name (text)
- **Price per SqM**: Price per square meter (number)

### Sample Laminates Data:
```csv
Name,Price per SqM
2614 SF,12.50
3233 HG,15.30
362 SUD,18.75
Oak Veneer,22.40
```

## Material Compatibility Rules

### Critical Requirements:
1. **Laminate Matching**: For placement compatibility, top and bottom laminates must be identical
2. **Thickness Matching**: Core thickness must match exactly between part requirement and board
3. **Grade Upgrading**: Core materials can only be upgraded to equal or higher grades
4. **No Downgrades**: Parts cannot be placed on lower grade materials

### Examples:
- ✅ Part requires `2614 SF_18MR_2614 SF` → Can use board with `2614 SF_18BWR_2614 SF` (upgrade MR→BWR)
- ❌ Part requires `2614 SF_18BWR_2614 SF` → Cannot use board with `2614 SF_18MR_2614 SF` (downgrade)
- ❌ Part requires `2614 SF_18MR_2614 SF` → Cannot use board with `3233 HG_18MR_3233 HG` (laminate mismatch)

## Data Preparation Tips

### From Excel:
1. Prepare your data in Excel with exact column headers
2. Select all data including headers
3. Copy (Ctrl+C)
4. Paste directly into OptiWise text areas

### Common Issues:
- Missing or misspelled column headers
- Extra spaces in material names
- Inconsistent laminate names between parts and laminate database
- Missing core materials referenced in parts list

## File Format Support

- **Primary**: CSV paste (copy from Excel)
- **Secondary**: Direct CSV text input
- **Auto-conversion**: Tab-separated values from Excel clipboard