# Clear Air Window — AWS SAM Deployment Helper (PowerShell)
param(
    [string]$StackName = "clear-air-window",
    [string]$Region = "ap-south-1",
    [string]$OpenAQKey = "",
    [string]$CpcbKey = ""
)

$ErrorActionPreference = "Stop"

$samCmd = Get-Command sam -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source -First 1
if (-not $samCmd) {
    $candidates = @(
        "C:\Program Files\Amazon\AWSSAMCLI\bin\sam.cmd",
        "C:\Program Files\Amazon\AWSSAMCLI\runtime\Scripts\sam.exe"
    )
    $samCmd = $candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
}
if (-not $samCmd) {
    throw "AWS SAM CLI not found in PATH or C:\Program Files\Amazon\AWSSAMCLI."
}

Write-Host "Using SAM CLI: $samCmd" -ForegroundColor DarkGray
Write-Host "Building AWS SAM application..." -ForegroundColor Cyan
& $samCmd build --template-file infra/template.yaml

Write-Host "Deploying stack '$StackName' to region '$Region'..." -ForegroundColor Cyan
& $samCmd deploy `
  --stack-name $StackName `
  --region $Region `
  --capabilities CAPABILITY_IAM `
  --resolve-s3 `
  --parameter-overrides "OpenAQApiKey=$OpenAQKey CpcbApiKey=$CpcbKey"

Write-Host "Deployment complete. Copy the DashboardApiUrl output into AWS Amplify VITE_API_BASE_URL." -ForegroundColor Green
