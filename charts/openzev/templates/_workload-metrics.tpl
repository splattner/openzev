{{- define "openzev.metricsVolume" -}}
- name: workload-metrics
  emptyDir:
    medium: Memory
    sizeLimit: {{ .Values.metrics.workloads.storageMiB }}Mi
{{- end -}}

{{- define "openzev.metricsDirectory" -}}
- name: PROMETHEUS_MULTIPROC_DIR
  value: /run/openzev-metrics
{{- end -}}

{{- define "openzev.metricsMount" -}}
- name: workload-metrics
  mountPath: /run/openzev-metrics
{{- end -}}

{{- define "openzev.metricsReader" -}}
{{- $metrics := .Values.metrics -}}
- name: workload-metrics
  image: "{{ .Values.backend.image.repository }}:{{ include "openzev.imageTag" (dict "tag" .Values.backend.image.tag "context" .) }}"
  imagePullPolicy: {{ .Values.backend.image.pullPolicy }}
  command: ["python", "-m", "metrics_http"]
  ports:
    - name: {{ $metrics.portName | quote }}
      containerPort: {{ $metrics.port }}
      protocol: TCP
  env:
    {{- include "openzev.metricsDirectory" . | nindent 4 }}
    - name: DEBUG
      value: {{ .Values.debug | quote }}
    - name: METRICS_ENABLED
      value: "true"
    - name: METRICS_PORT
      value: {{ $metrics.port | quote }}
    - name: METRICS_PATH
      value: {{ $metrics.path | quote }}
    {{- range $key, $value := $metrics.extraEnv }}
    - name: {{ $key }}
      value: {{ $value | quote }}
    {{- end }}
  volumeMounts:
    {{- include "openzev.metricsMount" . | nindent 4 }}
      readOnly: true
  {{- with $metrics.securityContext }}
  securityContext:
    {{- toYaml . | nindent 4 }}
  {{- end }}
  {{- with $metrics.workloads.resources }}
  resources:
    {{- toYaml . | nindent 4 }}
  {{- end }}
{{- end -}}
