import KnowledgeList from "../components/knowledge/KnowledgeList";

export default function ConsulterPage() {
  return (
    <section className="card">
      <h2>Consulter</h2>
      <p className="hint">Parcourez les connaissances enregistrées et indexées en base.</p>
      <KnowledgeList />
    </section>
  );
}
