import { useCallback, useEffect, useState } from "react";
import {
  annotateApi,
  type Assignment,
  type Confidence,
  type ScreenWinner,
} from "./api";
import { useT } from "../../shared/i18n";

/**
 * Estado de uma sessão de anotação.
 *
 * Uma decisão que parece pequena e não é: o rascunho **zera a cada par**.
 * Manter a nota anterior como padrão faria a pessoa confirmar o que já estava
 * lá em vez de julgar — e cem confirmações seguidas produzem um gold set que
 * mede inércia, não opinião.
 */
export function useAnnotation(runId: string, annotator: string) {
  const t = useT();
  const [assignment, setAssignment] = useState<Assignment | null>(null);
  const [completed, setCompleted] = useState(0);
  const [total, setTotal] = useState(0);
  const [done, setDone] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [winner, setWinner] = useState<ScreenWinner | null>(null);
  const [confidence, setConfidence] = useState<Confidence | null>(null);
  const [scores, setScores] = useState<
    Record<string, Partial<Record<"first" | "second", number>>>
  >({});
  const [note, setNote] = useState("");

  const limparRascunho = useCallback(() => {
    setWinner(null);
    setConfidence(null);
    setScores({});
    setNote("");
  }, []);

  const carregar = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const resp = await annotateApi.next(runId, annotator);
      setCompleted(resp.completed);
      setTotal(resp.total);
      if (resp.done) {
        setDone(true);
        setAssignment(null);
      } else {
        setDone(false);
        setAssignment(resp.assignment);
      }
      limparRascunho();
    } catch (e) {
      setError(e instanceof Error ? e.message : t.label.falhaCarregar);
    } finally {
      setLoading(false);
    }
  }, [runId, annotator, limparRascunho, t.label.falhaCarregar]);

  useEffect(() => {
    void carregar();
  }, [carregar]);

  const pontuar = useCallback(
    (criterio: string, lado: "first" | "second", valor: number) => {
      setScores((atual) => {
        const anterior = atual[criterio] ?? {};
        return { ...atual, [criterio]: { ...anterior, [lado]: valor } };
      });
    },
    []
  );

  /** Confiança é obrigatória: ela é o que permite refazer a análise sem os
   * casos duvidosos e mostrar que a conclusão não depende deles. */
  const pronto = assignment !== null && winner !== null && confidence !== null;

  const enviar = useCallback(async () => {
    if (!assignment || !winner || !confidence) return;
    setSaving(true);
    setError(null);
    try {
      await annotateApi.submit(runId, {
        assignment_id: assignment.assignment_id,
        winner,
        confidence,
        scores,
        note: note.trim() || null,
      });
      await carregar();
    } catch (e) {
      setError(e instanceof Error ? e.message : t.label.falhaSalvar);
    } finally {
      setSaving(false);
    }
  }, [
    assignment,
    winner,
    confidence,
    scores,
    note,
    runId,
    carregar,
    t.label.falhaSalvar,
  ]);

  return {
    assignment,
    completed,
    total,
    done,
    loading,
    saving,
    error,
    winner,
    setWinner,
    confidence,
    setConfidence,
    scores,
    pontuar,
    note,
    setNote,
    pronto,
    enviar,
    recarregar: carregar,
  };
}
