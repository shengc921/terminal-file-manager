# Plays another program in test_drag.py: a small window in the top left corner
# made with Windows' own parts, so it knows nothing about project8.
#   Files in -Give can be dragged out of it. What is dropped on it is written to
#   -Log: the files, and what may be done with them (Copy, Move ...).
param([string]$Log, [string[]]$Give, [switch]$Text)
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{
    Text = 'project8 test'; StartPosition = 'Manual'; Location = '0,0'; Size = '300,200'
    TopMost = $true; AllowDrop = $true; FormBorderStyle = 'None'; BackColor = 'SteelBlue' }
$form.Add_MouseDown({
    $data = New-Object Windows.Forms.DataObject
    if ($Text) { $data.SetText('only text') }
    else {
        $files = New-Object Collections.Specialized.StringCollection
        $files.AddRange($Give)
        $data.SetFileDropList($files) }
    $result = $form.DoDragDrop($data, 'Copy,Move')       # like Explorer: the target chooses
    Set-Content -LiteralPath $Log "gave: $result" -Encoding utf8 })
$form.Add_DragEnter({ $_.Effect = $_.AllowedEffect -band 'Copy' })
$form.Add_DragDrop({
    $lines = @("may: $($_.AllowedEffect)") + $_.Data.GetData('FileDrop')
    Set-Content -LiteralPath $Log $lines -Encoding utf8 })
$form.Add_Shown({ Set-Content -LiteralPath $Log 'ready' -Encoding utf8 })
[void]$form.ShowDialog()
