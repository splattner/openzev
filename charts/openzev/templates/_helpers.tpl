{{- define "openzev.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" -}}
{{- end -}}

{{- define "openzev.fullname" -}}
{{- if .Values.fullnameOverride -}}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- $name := default .Chart.Name .Values.nameOverride -}}
{{- if contains $name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- define "openzev.labels" -}}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version | replace "+" "_" }}
app.kubernetes.io/name: {{ include "openzev.name" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
{{- if .Values.commonLabels }}
{{ toYaml .Values.commonLabels }}
{{- end }}
{{- end -}}

{{- define "openzev.mediaClaimName" -}}
{{- if .Values.media.pvc.existingClaim -}}
{{- .Values.media.pvc.existingClaim -}}
{{- else -}}
{{- printf "%s-media" (include "openzev.fullname" .) -}}
{{- end -}}
{{- end -}}

{{- define "openzev.imageTag" -}}
{{- if .tag -}}
{{- .tag -}}
{{- else -}}
{{- $appVersion := toString .context.Chart.AppVersion -}}
{{- if hasPrefix "v" $appVersion -}}
{{- $appVersion -}}
{{- else -}}
{{- printf "v%s" $appVersion -}}
{{- end -}}
{{- end -}}
{{- end -}}

{{- /* One secret variable, from a Kubernetes Secret when one is named and otherwise inline.
Takes a dict: name, secret (the existingSecret values) and value. */}}
{{- define "openzev.secretEnv" -}}
- name: {{ .name }}
  {{- if .secret.name }}
  valueFrom:
    secretKeyRef:
      name: {{ .secret.name }}
      key: {{ .secret.key }}
  {{- else }}
  value: {{ .value | quote }}
  {{- end }}
{{- end -}}

{{- /* What every Django process needs to start: backend, worker, beat and the metrics exporter. */}}
{{- define "openzev.connectionEnv" -}}
{{ include "openzev.secretEnv" (dict "name" "SECRET_KEY" "secret" .Values.secretKey.existingSecret "value" .Values.secretKey.value) }}
{{ include "openzev.secretEnv" (dict "name" "JWT_SIGNING_KEY" "secret" .Values.jwtSigningKey.existingSecret "value" .Values.jwtSigningKey.value) }}
{{ include "openzev.secretEnv" (dict "name" "DATABASE_URL" "secret" .Values.database.existingSecret "value" .Values.database.url) }}
- name: CELERY_BROKER_URL
  value: {{ .Values.redis.url | default .Values.valkey.url | quote }}
- name: DEBUG
  value: {{ .Values.debug | quote }}
- name: FRONTEND_URL
  value: {{ .Values.frontendUrl | quote }}
{{- end -}}

{{- /* What the backend and the worker share. MFA_ENCRYPTION_KEYS stays with the backend. */}}
{{- define "openzev.applicationEnv" -}}
{{ include "openzev.connectionEnv" . }}
- name: CACHE_URL
  value: {{ .Values.redis.cacheUrl | default .Values.valkey.cacheUrl | quote }}
{{- if or .Values.backupEncryptionKeys.existingSecret.name .Values.backupEncryptionKeys.value }}
{{ include "openzev.secretEnv" (dict "name" "BACKUP_ENCRYPTION_KEYS" "secret" .Values.backupEncryptionKeys.existingSecret "value" .Values.backupEncryptionKeys.value) }}
{{- end }}
{{- if or .Values.credentialEncryptionKeys.existingSecret.name .Values.credentialEncryptionKeys.value }}
{{ include "openzev.secretEnv" (dict "name" "CREDENTIAL_ENCRYPTION_KEYS" "secret" .Values.credentialEncryptionKeys.existingSecret "value" .Values.credentialEncryptionKeys.value) }}
{{- end }}
{{- if or .Values.integrationEncryptionKeys.existingSecret.name .Values.integrationEncryptionKeys.value }}
{{ include "openzev.secretEnv" (dict "name" "INTEGRATION_ENCRYPTION_KEYS" "secret" .Values.integrationEncryptionKeys.existingSecret "value" .Values.integrationEncryptionKeys.value) }}
{{- end }}
{{- if .Values.installationReporting.disabled }}
- name: OPENZEV_TELEMETRY_DISABLED
  value: "true"
{{- end }}
- name: EMAIL_BACKEND
  value: {{ .Values.email.backend | quote }}
- name: EMAIL_HOST
  value: {{ .Values.email.host | quote }}
- name: EMAIL_PORT
  value: {{ .Values.email.port | quote }}
- name: EMAIL_USE_TLS
  value: {{ .Values.email.useTls | quote }}
- name: EMAIL_HOST_USER
  value: {{ .Values.email.hostUser | quote }}
- name: DEFAULT_FROM_EMAIL
  value: {{ .Values.email.defaultFromEmail | quote }}
{{ include "openzev.secretEnv" (dict "name" "EMAIL_HOST_PASSWORD" "secret" .Values.email.existingSecret "value" "") }}
{{- if .Values.backend.allowedHosts }}
- name: ALLOWED_HOSTS
  value: {{ .Values.backend.allowedHosts | quote }}
{{- end }}
{{- end -}}
