import React, { useState, useEffect } from 'react';
import { CityMeta, HealthResponse, ModelSchema, PredictionRequest, PredictionResponse } from '../../types';
import { capabilityOk, dataFingerprint, fmt } from '../../utils/formatters';
import { apiClient } from '../../services/apiClient';
import { Sparkles, AlertTriangle, Info, CheckCircle2, ChevronDown, ChevronUp } from 'lucide-react';

interface PredictionFormProps {
  cities: CityMeta[];
  health: HealthResponse | null;
}

export const PredictionForm: React.FC<PredictionFormProps> = ({ cities, health }) => {
  const [schema, setSchema] = useState<ModelSchema | null>(null);
  const [isLoadingSchema, setIsLoadingSchema] = useState(true);
  const [formData, setFormData] = useState<Record<string, any>>({});
  const [missingFields, setMissingFields] = useState<Record<string, boolean>>({});
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [isPredicting, setIsPredicting] = useState(false);
  const [predictionResult, setPredictionResult] = useState<PredictionResponse | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [showRawJson, setShowRawJson] = useState(false);

  const caps = health?.capabilities || {};
  const isPredictReady = capabilityOk(caps, 'predict') && (health?.model_loaded ?? true);

  // Load schema
  useEffect(() => {
    async function load() {
      try {
        const s = await apiClient.modelSchema();
        // console.log(s)
        setSchema(s);

        // Prepopulate default form values
        const initialData: Record<string, any> = {};
        const firstCity = cities[0]?.city || 'London';
        initialData.city = firstCity;
        const cMeta = cities.find((c) => c.city === firstCity);
        const center = cMeta?.center || [-0.1276, 51.5072];

        if (s.fields) {
          for (const [k, field] of Object.entries(s.fields)) {
            if (k === 'city') {
              initialData[k] = firstCity;
            } else if (k === 'lon') {
              initialData[k] = center[0];
            } else if (k === 'lat') {
              initialData[k] = center[1];
            } else if (k === 'year') {
              initialData[k] = field.max || 2024;
            } else if (field.allowed && field.allowed.length > 0) {
              initialData[k] = field.allowed[0];
            } else if (field.type === 'bool') {
              initialData[k] = false;
            } else if (field.type === 'int' || field.type === 'float') {
              initialData[k] = field.min ?? 0;
            } else {
              initialData[k] = '';
            }
          }
        }
        setFormData(initialData);
      } catch (err: any) {
        setApiError(`Không thể nạp model_schema: ${err.message}`);
      } finally {
        setIsLoadingSchema(false);
      }
    }
    load();
  }, [cities]);

  // Handle city change to update lat/lon default
  const handleCityChange = (cityName: string) => {
    const cMeta = cities.find((c) => c.city === cityName);
    const center = cMeta?.center || [0, 0];
    setFormData((prev) => ({
      ...prev,
      city: cityName,
      lon: center[0],
      lat: center[1]
    }));
  };

  const handleInputChange = (key: string, value: any) => {
    setFormData((prev) => ({ ...prev, [key]: value }));
    if (errors[key]) {
      setErrors((prev) => {
        const next = { ...prev };
        delete next[key];
        return next;
      });
    }
  };

  const toggleMissingField = (key: string) => {
    const isNowMissing = !missingFields[key];
    setMissingFields((prev) => ({ ...prev, [key]: isNowMissing }));
    if (isNowMissing) {
      setFormData((prev) => ({ ...prev, [key]: null }));
    } else {
      setFormData((prev) => ({ ...prev, [key]: 0 }));
    }
  };

  const validate = () => {
    if (!schema?.fields) return false;
    const newErrors: Record<string, string> = {};

    for (const [k, s] of Object.entries(schema.fields)) {
      if (missingFields[k]) {
        if (s.required) {
          newErrors[k] = 'Trường này bắt buộc, không được để trống';
        }
        continue;
      }

      const v = formData[k];
      if (v === null || v === undefined || v === '') {
        if (s.required) {
          newErrors[k] = 'Trường bắt buộc';
        }
        continue;
      }

      if (s.allowed && !s.allowed.includes(v)) {
        newErrors[k] = `Giá trị không thuộc danh sách cho phép: ${s.allowed.join(', ')}`;
      } else if (s.type === 'int' || s.type === 'float') {
        const num = Number(v);
        if (Number.isNaN(num)) {
          newErrors[k] = 'Phải là số hợp lệ';
        } else if (s.min !== undefined && num < s.min) {
          newErrors[k] = `Nhỏ hơn giá trị tối thiểu [${s.min}]`;
        } else if (s.max !== undefined && num > s.max) {
          newErrors[k] = `Lớn hơn giá trị tối đa [${s.max}]`;
        }
      }
    }

    setErrors(newErrors);
    return Object.keys(newErrors).length === 0;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!validate()) return;

    setIsPredicting(true);
    setApiError(null);
    setPredictionResult(null);

    try {
      const payload: PredictionRequest = { ...formData, 'direction': null } as any;
      // console.log(payload)
      const res = await apiClient.predict(payload);
      setPredictionResult(res);
    } catch (err: any) {
      setApiError(`${err.code || 'error'}: ${err.message || 'Lỗi dự báo'}`);
    } finally {
      setIsPredicting(false);
    }
  };

  if (!isPredictReady) {
    return (
      <div className="bg-red-50 border border-red-200 text-red-900 p-5 rounded-xl text-sm flex items-start space-x-3">
        <AlertTriangle className="w-5 h-5 text-red-600 flex-shrink-0 mt-0.5" />
        <div>
          <h4 className="font-bold text-base">Model chưa sẵn sàng</h4>
          <p className="mt-1 text-xs text-red-700">
            Capability `predict` hoặc `model_loaded` đang là false. Backend chưa sẵn sàng phục vụ dự báo AADT.
          </p>
          <button
            disabled
            className="mt-3 bg-red-200 text-red-700 text-xs px-4 py-2 rounded-lg font-medium cursor-not-allowed"
          >
            Dự báo AADT (Bị khóa)
          </button>
        </div>
      </div>
    );
  }

  const fp = dataFingerprint(health);
  const sv = schema?.data_version;
  const versionMismatch = fp && sv && fp !== sv;

  return (
    <div className="space-y-6 max-w-4xl">
      {/* Information Callout */}
      <div className="bg-blue-50 border border-blue-200 p-4 rounded-xl text-xs text-blue-900 space-y-2">
        <div className="flex items-center space-x-2 font-bold text-sm text-blue-950">
          <Sparkles className="w-4 h-4 text-blue-600" />
          <span>Mô hình AADT Machine Learning</span>
        </div>
        <p>
          Model version: <strong className="font-semibold">{schema?.model_version || 'chưa rõ phiên bản'}</strong> · Đơn vị đầu ra: <strong>{schema?.target_unit || 'vehicles_per_day'}</strong>.
        </p>
        <p className="text-blue-800">
          <Info className="w-3.5 h-3.5 inline mr-1 text-blue-600" />
          Mô hình chỉ áp dụng trong miền dữ liệu huấn luyện. Thay đổi input là thay đổi đầu vào mô hình, không phải tác động nhân quả của việc sửa đường.
        </p>
      </div>

      {versionMismatch && (
        <div className="bg-amber-50 border border-amber-200 text-amber-800 p-3 rounded-lg text-xs flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-amber-600 flex-shrink-0" />
          <span>
            Model được huấn luyện trên phiên bản dữ liệu <code>{sv}</code>, khác bản đang hiển thị <code>{fp}</code>.
          </span>
        </div>
      )}

      {/* Prediction Form */}
      <form onSubmit={handleSubmit} className="bg-white p-6 rounded-xl border border-slate-200 shadow-xs space-y-6">
        <h3 className="font-bold text-slate-800 text-sm pb-2 border-b border-slate-100">
          Nhập thông số đoạn đường cần dự báo
        </h3>

        {schema && schema.fields ? (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
            {Object.entries(schema.fields).map(([k, s]) => {
              // hard code, remove direction from form
              if (k == 'direction') return null;

              const label = `${k}${s.unit ? ` (${s.unit})` : ''}${s.required ? ' *' : ''}`;
              const isMissing = Boolean(missingFields[k]);
              const error = errors[k];

              if (s.allowed) {
                const options = s.required ? s.allowed : ['(chưa rõ)', ...s.allowed];
                return (
                  <div key={k}>
                    <label className="block font-semibold text-slate-700 mb-1">{label}</label>
                    <select
                      value={formData[k] ?? '(chưa rõ)'}
                      onChange={(e) => {
                        const val = e.target.value === '(chưa rõ)' ? null : e.target.value;
                        if (k === 'city' && val) handleCityChange(val);
                        else handleInputChange(k, val);
                      }}
                      className="w-full bg-slate-50 border border-slate-300 rounded px-2.5 py-1.5 focus:ring-1 focus:ring-blue-500 font-medium"
                    >
                      {options.map((opt) => (
                        <option key={String(opt)} value={String(opt)}>
                          {String(opt)}
                        </option>
                      ))}
                    </select>
                    {error && <p className="text-[11px] text-red-600 mt-0.5">{error}</p>}
                  </div>
                );
              }

              // if (s.type === 'bool') {
              //   return (
              //     <div key={k} className="flex items-center space-x-2 pt-6">
              //       <input
              //         type="checkbox"
              //         id={`check_${k}`}
              //         checked={Boolean(formData[k])}
              //         onChange={(e) => handleInputChange(k, e.target.checked)}
              //         className="rounded border-slate-300 text-blue-600 focus:ring-blue-500 h-4 w-4"
              //       />
              //       <label htmlFor={`check_${k}`} className="font-semibold text-slate-700 cursor-pointer">
              //         {label}
              //       </label>
              //     </div>
              //   );
              // }
              if (s.type === 'bool') {
                return (
                  <div key={k}>
                    <label className="block font-semibold text-slate-700 mb-1">
                      {label}
                    </label>

                    <select
                      value={
                        formData[k] === true ? 'yes' :
                          formData[k] === false ? 'no' : ''
                      }
                      onChange={(e) => {
                        const val = e.target.value === 'yes';
                        handleInputChange(k, val);
                      }}
                      className="w-full bg-slate-50 border border-slate-300 rounded px-2.5 py-1.5 focus:ring-1 focus:ring-blue-500 font-medium"
                    >
                      <option value="" disabled>-- Chọn --</option>
                      <option value="yes">Yes</option>
                      <option value="no">No</option>
                    </select>

                    {error && (
                      <p className="text-[11px] text-red-600 mt-0.5">{error}</p>
                    )}
                  </div>
                );
              }

              if (s.type === 'int' || s.type === 'float') {
                return (
                  <div key={k}>
                    <div className="flex justify-between items-center mb-1">
                      <label className="font-semibold text-slate-700">{label}</label>
                      {!s.required && (
                        <label className="text-[11px] text-slate-500 flex items-center space-x-1 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={isMissing}
                            onChange={() => toggleMissingField(k)}
                            className="rounded border-slate-300 h-3 w-3"
                          />
                          <span>chưa rõ (missing)</span>
                        </label>
                      )}
                    </div>
                    <input
                      type="number"
                      disabled={isMissing}
                      step={s.type === 'int' ? '1' : '0.0001'}
                      value={isMissing ? '' : formData[k] ?? ''}
                      onChange={(e) =>
                        handleInputChange(
                          k,
                          e.target.value === '' ? null : s.type === 'int' ? parseInt(e.target.value, 10) : parseFloat(e.target.value)
                        )
                      }
                      className="w-full bg-slate-50 border border-slate-300 rounded px-2.5 py-1.5 focus:ring-1 focus:ring-blue-500 font-medium disabled:opacity-40 disabled:bg-slate-100"
                    />
                    {error && <p className="text-[11px] text-red-600 mt-0.5">{error}</p>}
                  </div>
                );
              }

              return (
                <div key={k}>
                  <label className="block font-semibold text-slate-700 mb-1">{label}</label>
                  <input
                    type="text"
                    value={formData[k] || ''}
                    onChange={(e) => handleInputChange(k, e.target.value)}
                    className="w-full bg-slate-50 border border-slate-300 rounded px-2.5 py-1.5 focus:ring-1 focus:ring-blue-500 font-medium"
                  />
                  {error && <p className="text-[11px] text-red-600 mt-0.5">{error}</p>}
                </div>
              );
            })}
          </div>
        ) : (
          <div className="text-xs text-slate-400 italic">Đang tải cấu trúc dữ liệu mô hình...</div>
        )}

        <div className="pt-2">
          <button
            type="submit"
            disabled={isPredicting || isLoadingSchema}
            className="flex items-center space-x-2 bg-blue-600 text-white font-semibold text-xs px-5 py-2.5 rounded-lg hover:bg-blue-700 transition disabled:opacity-60 shadow-sm"
          >
            <Sparkles className="w-4 h-4" />
            <span>{isPredicting ? 'Đang dự báo...' : 'Dự báo AADT'}</span>
          </button>
        </div>
      </form>

      {/* Errors Banner */}
      {apiError && (
        <div className="bg-red-50 border border-red-200 text-red-900 p-4 rounded-xl text-xs flex items-center space-x-2">
          <AlertTriangle className="w-4 h-4 text-red-600 flex-shrink-0" />
          <span>{apiError}</span>
        </div>
      )}

      {/* Prediction Result Card */}
      {predictionResult && (
        <div className="bg-white p-6 rounded-xl border border-emerald-200 shadow-sm space-y-4">
          <div className="flex items-center space-x-2 text-emerald-700 font-bold text-sm">
            <CheckCircle2 className="w-5 h-5" />
            <span>Kết quả dự báo AADT thành công</span>
          </div>

          <div className="bg-emerald-50 border border-emerald-200 p-5 rounded-xl">
            <div className="text-xs text-emerald-800 font-semibold mb-1">predicted_aadt</div>
            <div className="text-3xl font-extrabold text-emerald-950">
              {predictionResult.predicted_aadt.toLocaleString()} <span className="text-sm font-semibold">{predictionResult.unit || 'vehicles_per_day'}</span>
            </div>
            <div className="text-xs text-emerald-800 mt-2 space-x-4">
              <span>
                Model version: <code>{fmt(predictionResult.model_version)}</code>
              </span>
              <span>
                Khoảng tham chiếu:{' '}
                <strong>
                  {predictionResult.reference_interval
                    ? `[${predictionResult.reference_interval[0].toLocaleString()} – ${predictionResult.reference_interval[1].toLocaleString()}]`
                    : 'N/A'}
                </strong>
              </span>
            </div>
          </div>

          {predictionResult.warnings && predictionResult.warnings.length > 0 && (
            <div className="space-y-1.5">
              {predictionResult.warnings.map((w, idx) => (
                <div key={idx} className="bg-amber-50 border border-amber-200 text-amber-900 p-2.5 rounded text-xs flex items-center space-x-2">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600 flex-shrink-0" />
                  <span>{w}</span>
                </div>
              ))}
            </div>
          )}

          {/* Full JSON Expand */}
          <div className="border-t border-slate-100 pt-3">
            <button
              onClick={() => setShowRawJson(!showRawJson)}
              className="flex items-center space-x-1.5 text-xs text-slate-500 hover:text-slate-800 font-medium"
            >
              <span>Response đầy đủ</span>
              {showRawJson ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
            </button>
            {showRawJson && (
              <pre className="mt-2 bg-slate-900 text-emerald-400 p-3 rounded text-[11px] overflow-x-auto">
                {JSON.stringify(predictionResult, null, 2)}
              </pre>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
