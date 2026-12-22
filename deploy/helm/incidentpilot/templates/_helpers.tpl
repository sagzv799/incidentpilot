{{- define "incidentpilot.name" -}}
{{- if contains "incidentpilot" .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-incidentpilot" .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "incidentpilot.selector" -}}
app.kubernetes.io/name: incidentpilot
app.kubernetes.io/instance: {{ .Release.Name }}
{{- end -}}

{{- define "incidentpilot.labels" -}}
{{ include "incidentpilot.selector" . }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}

{{- define "incidentpilot.container" -}}
image: "{{ .Values.image.repository }}:{{ .Values.image.tag | default .Chart.AppVersion }}"
imagePullPolicy: {{ .Values.image.pullPolicy }}
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities: {drop: [ALL]}
env:
  - name: INCIDENTPILOT_CONFIG
    value: /etc/incidentpilot/config.yaml
envFrom:
  - secretRef:
      name: {{ required "Set existingSecret to the name of a Secret with DATABASE_URL and your other secrets" .Values.existingSecret }}
volumeMounts:
  - {name: config, mountPath: /etc/incidentpilot, readOnly: true}
  - {name: tmp, mountPath: /tmp}
resources:
  {{- toYaml .Values.resources | nindent 2 }}
{{- end -}}
