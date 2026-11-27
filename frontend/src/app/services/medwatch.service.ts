import { Injectable, inject } from '@angular/core';
import { HttpClient, HttpParams } from '@angular/common/http';
import { Observable } from 'rxjs';
import { RecallsResponse, TriageResponse } from '../models/medwatch.model';

@Injectable({ providedIn: 'root' })
export class MedwatchService {
  private readonly http = inject(HttpClient);
  private readonly apiUrl = 'http://127.0.0.1:8000/api/v1';

  getRecalls(q = '', category = 'ALL', fdaClass = 'ALL', limit = 25): Observable<RecallsResponse> {
    const params = new HttpParams()
      .set('q', q)
      .set('category', category)
      .set('fda_class', fdaClass)
      .set('limit', limit);

    return this.http.get<RecallsResponse>(`${this.apiUrl}/recalls`, { params });
  }

  runTriage(recallNumber: string): Observable<TriageResponse> {
    return this.http.post<TriageResponse>(`${this.apiUrl}/triage`, {
      recall_number: recallNumber,
    });
  }
}