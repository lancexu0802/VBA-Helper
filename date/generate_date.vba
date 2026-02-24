Option Explicit

Public Sub Generate_TZ_Holiday_Inserts()

    Dim tableName As String
    tableName = "tz_holiday"
    
    Dim startDate As Date
    Dim endDate As Date
    
    startDate = DateSerial(2025, 1, 1)
    endDate = DateSerial(2032, 12, 31)
    
    Dim totalDays As Long
    totalDays = DateDiff("d", startDate, endDate) + 1
    
    Dim ws As Worksheet
    Set ws = EnsureSheet("sql_output")
    ws.Cells.Clear
    
    ws.Range("A1").Value = "sql"
    ws.Range("A1").Font.Bold = True
    ws.Columns("A").NumberFormat = "@"
    
    Dim d As Date
    Dim i As Long
    
    d = startDate
    
    For i = 0 To totalDays - 1
    
        ws.Cells(i + 2, 1).Value = BuildInsertLine(tableName, d)
        
        d = DateAdd("d", 1, d)
    
    Next i
    
    ws.Columns("A").AutoFit
    
    MsgBox totalDays & " rows generated successfully.", vbInformation

End Sub


Private Function BuildInsertLine(ByVal tableName As String, ByVal d As Date) As String

    Dim dStr As String
    dStr = Format$(d, "yyyy-mm-dd")
    
    ' 0 = Monday ... 6 = Sunday
    Dim weekdayNum As Integer
    weekdayNum = VBA.Weekday(d, vbMonday) - 1
    
    Dim isWeekend As Integer
    
    If weekdayNum >= 5 Then
        isWeekend = 1
    Else
        isWeekend = 0
    End If
    
    BuildInsertLine = _
        "INSERT INTO `" & tableName & "` (`ddate`,`weekday_num`,`is_weekend`) VALUES " & _
        "('" & dStr & "'," & weekdayNum & "," & isWeekend & ");"

End Function


Private Function EnsureSheet(ByVal sheetName As String) As Worksheet

    On Error Resume Next
    Set EnsureSheet = ThisWorkbook.Worksheets(sheetName)
    On Error GoTo 0
    
    If EnsureSheet Is Nothing Then
        Set EnsureSheet = ThisWorkbook.Worksheets.Add(After:=ThisWorkbook.Worksheets(ThisWorkbook.Worksheets.Count))
        EnsureSheet.Name = sheetName
    End If

End Function
