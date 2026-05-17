export default function StatCard({ label, value, sub, color = 'green' }) {
  const colorMap = {
    green: 'text-green-800',
    blue: 'text-blue-800',
    red: 'text-red-800',
    amber: 'text-amber-800',
    gray: 'text-gray-800',
  };

  return (
    <div className="bg-white rounded-lg shadow p-4 border-l-4 border-green-600">
      <p className="text-sm text-gray-500">{label}</p>
      <p className={`text-2xl font-bold mt-1 ${colorMap[color] || 'text-green-800'}`}>
        {value}
      </p>
      {sub && <p className="text-xs text-gray-400 mt-1">{sub}</p>}
    </div>
  );
}
