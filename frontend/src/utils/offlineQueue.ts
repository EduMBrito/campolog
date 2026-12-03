import { openDB, type DBSchema, type IDBPDatabase } from 'idb';
import { cadernoService } from '../services/cadernoService';
import { respostaDoErro } from './erros';

// ---------------------------------------------------------------------------
// Fila de sincronização offline (M8 - PWA)
//
// Armazenamento: IndexedDB (via 'idb'), guardando o arquivo (File/Blob) de
// forma nativa — sem converter para Base64. Isso evita o limite de ~5MB e a
// inflação de ~33% do localStorage, não bloqueia a main thread e permite
// operações atômicas por chave (sem race condition na sincronização).
// ---------------------------------------------------------------------------

const DB_NAME = 'campolog-offline';
const DB_VERSION = 1;
const STORE = 'fila-diario';

export interface RegistoPendente {
    _localId?: number; // chave auto-incremental do IndexedDB
    operacao: 'criar' | 'atualizar' | 'deletar';
    registoId?: number; // id do registo no servidor (para 'atualizar' e 'deletar')
    ciclo?: number; // não usados na exclusão
    tipo?: string;
    descricao?: string;
    anexo?: Blob | null; // arquivo físico guardado nativamente
    anexoNome?: string;
    criadoEm: number;
}

interface CampoLogDB extends DBSchema {
    [STORE]: {
        key: number;
        value: RegistoPendente;
    };
}

let dbPromise: Promise<IDBPDatabase<CampoLogDB>> | null = null;

// Guarda de concorrência: chamadas simultâneas a sincronizarPendentes
// (ex.: App e a página de Diário no mesmo evento 'online') compartilham a
// mesma execução em andamento — evita envio duplicado e faz todos os
// chamadores aguardarem a conclusão real antes de seguir.
let sincronizacaoEmAndamento: Promise<void> | null = null;

const getDB = (): Promise<IDBPDatabase<CampoLogDB>> => {
    if (!dbPromise) {
        dbPromise = openDB<CampoLogDB>(DB_NAME, DB_VERSION, {
            upgrade(db) {
                if (!db.objectStoreNames.contains(STORE)) {
                    db.createObjectStore(STORE, { keyPath: '_localId', autoIncrement: true });
                }
            },
        });
    }
    return dbPromise;
};

export const offlineQueue = {
    // Enfileira um novo registro para envio posterior. Retorna a chave local.
    salvar: async (dados: Omit<RegistoPendente, '_localId' | 'criadoEm'>): Promise<number> => {
        const db = await getDB();
        return db.add(STORE, { ...dados, criadoEm: Date.now() });
    },

    obterFila: async (): Promise<RegistoPendente[]> => {
        const db = await getDB();
        return db.getAll(STORE);
    },

    contarPendentes: async (): Promise<number> => {
        const db = await getDB();
        return db.count(STORE);
    },

    // Remove da fila quaisquer operações pendentes de um registo do servidor.
    // Usado ao excluir offline um registo que tinha edições ainda não enviadas
    // (evita enviar um PATCH para algo que será apagado).
    removerPendentesDoRegisto: async (registoId: number): Promise<void> => {
        const db = await getDB();
        const tx = db.transaction(STORE, 'readwrite');
        for (const item of await tx.store.getAll()) {
            if (item.registoId === registoId && item._localId !== undefined) {
                await tx.store.delete(item._localId);
            }
        }
        await tx.done;
    },

    // Envia todos os registros pendentes. Cada item é removido individualmente
    // ao ser confirmado pelo servidor; falhas mantêm o item na fila para a
    // próxima tentativa, sem afetar os demais (operação atômica por chave).
    sincronizarPendentes: async (): Promise<void> => {
        if (!navigator.onLine) return;
        if (sincronizacaoEmAndamento) return sincronizacaoEmAndamento;

        const executar = async () => {
            const pendentes = await offlineQueue.obterFila();
            if (pendentes.length === 0) return;

            console.log(`📡 Sincronizando ${pendentes.length} registro(s) offline...`);
            const db = await getDB();

            for (const item of pendentes) {
                try {
                    if (item.operacao === 'deletar' && item.registoId !== undefined) {
                        try {
                            await cadernoService.deleteRegisto(item.registoId);
                        } catch (err) {
                            // 404/410: registo já não existe no servidor → exclusão
                            // já concluída; segue para remover o item da fila.
                            const status = respostaDoErro(err)?.status;
                            if (status !== 404 && status !== 410) throw err;
                        }
                    } else {
                        const formData = new FormData();
                        formData.append('ciclo', String(item.ciclo));
                        formData.append('tipo', item.tipo ?? '');
                        formData.append('descricao', item.descricao ?? '');
                        if (item.anexo) {
                            formData.append('anexo', item.anexo, item.anexoNome || 'anexo.jpg');
                        }

                        if (item.operacao === 'atualizar' && item.registoId !== undefined) {
                            await cadernoService.patchRegisto(item.registoId, formData);
                        } else {
                            await cadernoService.createRegisto(formData);
                        }
                    }

                    // Sucesso confirmado pelo servidor → remove apenas este item.
                    if (item._localId !== undefined) {
                        await db.delete(STORE, item._localId);
                    }
                } catch (error) {
                    // Mantém na fila e tenta novamente na próxima reconexão.
                    console.error('Falha ao sincronizar item da fila offline.', error);
                }
            }
        };

        sincronizacaoEmAndamento = executar().finally(() => {
            sincronizacaoEmAndamento = null;
        });
        return sincronizacaoEmAndamento;
    },
};
