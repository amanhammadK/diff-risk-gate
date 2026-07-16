{{- define "pr-review-bot.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "pr-review-bot.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- pr-review-bot := default .Chart.Name .Values.nameOverride }}
{{- if contains pr-review-bot .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name pr-review-bot | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "pr-review-bot.labels" -}}
helm.sh/chart: {{ include "pr-review-bot.name" . }}-{{ .Chart.Version | replace "+" "_" }}
{{ include "pr-review-bot.selectorLabels" . }}
{{- if .Chart.AppVersion }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- end }}

{{- define "pr-review-bot.selectorLabels" -}}
app.kubernetes.io/name: {{ include "pr-review-bot.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end }}
{{- define "pr-review-bot.serviceAccountName" -}}
{{- if .Values.serviceAccount.create }}
{{- default (include "pr-review-bot.fullname" .) .Values.serviceAccount.name }}
{{- else }}
{{- default "default" .Values.serviceAccount.name }}
{{- end }}
{{- end }}
