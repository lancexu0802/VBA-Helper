
Sub SPP_RT_Daily_to_Hourly_Interval()

    ' ==============================
    ' Source worksheet
    ' ==============================
    Dim src As Worksheet
    Set src = Sheets("RTBM-LMP-DAILY-SL-20251217")
    
    Const INTERVAL_COL As Long = 1   ' column A
    Const LAST_COL As String = "H"   ' last data column
    
    ' ==============================
    ' Ask user for hour
    ' ==============================
    Dim inputHour As Variant
    inputHour = InputBox("Please enter hour (0-23):", "Select Hour")
    If inputHour = "" Then Exit Sub
    
    If Not IsNumeric(inputHour) Then
        MsgBox "Hour must be a number between 0 and 23"
        Exit Sub
    End If
    
    Dim h As Integer
    h = CInt(inputHour)
    
    If h < 0 Or h > 23 Then
        MsgBox "Hour must be between 0 and 23"
        Exit Sub
    End If
    
    ' ==============================
    ' Ask user for minute
    ' ==============================
    Dim inputMinute As Variant
    inputMinute = InputBox("Please enter minute (0-55, multiple of 5):", "Select Minute")
    If inputMinute = "" Then Exit Sub
    
    If Not IsNumeric(inputMinute) Then
        MsgBox "Minute must be a number"
        Exit Sub
    End If
    
    Dim m As Integer
    m = CInt(inputMinute)
    
    If m < 0 Or m > 55 Or m Mod 5 <> 0 Then
        MsgBox "Minute must be between 0 and 55 and divisible by 5"
        Exit Sub
    End If
    
    ' ==============================
    ' Extract date from sheet name
    ' RTBM-LMP-DAILY-SL-20251217
    ' ==============================
    Dim sheetDate As String
    sheetDate = Right(src.Name, 8)   ' YYYYMMDD
    
    Dim yyyy As String, mm As String, dd As String
    yyyy = Left(sheetDate, 4)
    mm = Mid(sheetDate, 5, 2)
    dd = Right(sheetDate, 2)
    
    ' ==============================
    ' Build interval string (MM/DD/YYYY HH:MM:SS)
    ' ==============================
    Dim intervalStr As String
    intervalStr = mm & "/" & dd & "/" & yyyy & _
                  " " & Format(h, "00") & ":" & Format(m, "00") & ":00"
    
    ' ==============================
    ' Prepare target sheet
    ' ==============================
    Dim sheetName As String
    sheetName = Format(h, "00") & "_" & Format(m, "00")
    
    Dim ws As Worksheet
    On Error Resume Next
    Set ws = Sheets(sheetName)
    On Error GoTo 0
    
    Application.ScreenUpdating = False
    Application.DisplayAlerts = False
    
    If ws Is Nothing Then
        Set ws = Sheets.Add
        ws.Name = sheetName
    Else
        ws.Cells.Clear
    End If
    
    ' ==============================
    ' Copy header
    ' ==============================
    src.Rows(1).Copy ws.Rows(1)
    
    ' ==============================
    ' Filter by exact string match
    ' ==============================
    Dim lastRow As Long
    lastRow = src.Cells(src.Rows.Count, INTERVAL_COL).End(xlUp).Row
    
    src.Rows(1).AutoFilter Field:=INTERVAL_COL, Criteria1:=intervalStr
    
    On Error Resume Next
    src.Range("A1:" & LAST_COL & lastRow).SpecialCells(xlCellTypeVisible).Copy ws.Range("A1")
    On Error GoTo 0
    
    src.AutoFilterMode = False
    
    ' ==============================
    ' Restore application state
    ' ==============================
    Application.DisplayAlerts = True
    Application.ScreenUpdating = True
    
    MsgBox "Done: interval sheet generated for " & intervalStr

End Sub
