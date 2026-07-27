param(
  [Parameter(Mandatory=$true)][string]$ResourceGroup,
  [Parameter(Mandatory=$true)][string]$Location,
  [Parameter(Mandatory=$true)][string]$Prefix,
  [Parameter(Mandatory=$true)][string]$Image,
  [Parameter(Mandatory=$true)][string]$AzureOpenAIEndpoint,
  [Parameter(Mandatory=$true)][string]$EconomyDeployment,
  [Parameter(Mandatory=$true)][string]$CapableDeployment
)

az group create --name $ResourceGroup --location $Location
az deployment group create `
  --resource-group $ResourceGroup `
  --template-file "$PSScriptRoot/main.bicep" `
  --parameters prefix=$Prefix image=$Image azureOpenAIEndpoint=$AzureOpenAIEndpoint `
    economyDeployment=$EconomyDeployment capableDeployment=$CapableDeployment
