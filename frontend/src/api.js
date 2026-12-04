import axios from 'axios';

const api = axios.create({
  baseURL: '/api',
  timeout: 180000,
});

export async function fetchHealth() {
  const { data } = await api.get('/health');
  return data;
}

export async function fetchSkills() {
  const { data } = await api.get('/skills');
  return data.skills || [];
}

export async function createSkill(payload) {
  const { data } = await api.post('/skills', payload);
  return data.skill;
}

export async function updateSkill(skillId, payload) {
  const { data } = await api.put(`/skills/${encodeURIComponent(skillId)}`, payload);
  return data.skill;
}

export async function deleteSkill(skillId) {
  const { data } = await api.delete(`/skills/${encodeURIComponent(skillId)}`);
  return data;
}

export async function draftSkillFromChat({ prompt, history, mode, maskAmounts }) {
  const { data } = await api.post('/skills/draft', {
    prompt,
    history,
    mode,
    mask_amounts: maskAmounts,
  });
  return data;
}

export async function uploadFiles(files) {
  const form = new FormData();
  for (const f of files) {
    form.append('files', f);
  }
  const { data } = await api.post('/files/parse', form, {
    headers: { 'Content-Type': 'multipart/form-data' },
  });
  return data.files || [];
}

export async function deleteFile(fileId) {
  await api.delete(`/files/${fileId}`);
}

export async function previewMask({ prompt, fileIds, maskAmounts }) {
  const { data } = await api.post('/preview-mask', {
    prompt,
    file_ids: fileIds,
    mask_amounts: maskAmounts,
  });
  return data;
}

export async function sendChat({ prompt, mode, skillId, fileIds, history, maskAmounts }) {
  const { data } = await api.post('/chat', {
    prompt,
    mode,
    skill_id: skillId || null,
    file_ids: fileIds,
    history,
    mask_amounts: maskAmounts,
  });
  return data;
}

export async function exportResult({ content, format, title }) {
  const response = await api.post(
    '/export',
    { content, format, title },
    { responseType: 'blob' }
  );
  const url = window.URL.createObjectURL(new Blob([response.data]));
  const link = document.createElement('a');
  link.href = url;
  link.setAttribute('download', `company_ai_report.${format}`);
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
