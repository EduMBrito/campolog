import api from './api';
import type { RegistoCampo, RelatorioCiclo } from '../types/api';

export const cadernoService = {
    getRegistos: () => api.get<RegistoCampo[]>('/caderno/diario/'),
    
    // Mudamos 'data' para receber FormData
    createRegisto: (formData: FormData) => api.post('/caderno/diario/', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
    }),
    
    updateRegisto: (id: number, formData: FormData) => api.put(`/caderno/diario/${id}/`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
    }),

    // Atualização parcial (usada pela sincronização offline de edições)
    patchRegisto: (id: number, formData: FormData) => api.patch(`/caderno/diario/${id}/`, formData, {
        headers: { 'Content-Type': 'multipart/form-data' }
    }),
    
    deleteRegisto: (id: number) => api.delete(`/caderno/diario/${id}/`),

    getRelatorioCiclo: (id: string) => api.get<RelatorioCiclo>(`/caderno/relatorios/ciclo/${id}/`),
    
};