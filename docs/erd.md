# Sơ đồ database (ERD)

19 bảng, sinh từ định nghĩa trong `modules/*/repositories`.

Đường liền là khóa ngoại thật trong database. Đường nét đứt là cột trỏ sang bảng khác nhưng không có ràng buộc. `login_codes` đứng riêng, gắn với người dùng qua email.

```mermaid
erDiagram
    meetings ||--o{ chat_messages : meeting_id
    users ||--o{ chat_messages : user_id
    meetings ||--o{ documents : meeting_id
    users ||--o{ documents : uploader_id
    meetings ||--o| guest_links : meeting_id
    meetings ||--o{ guest_requests : meeting_id
    organizations ||--o{ invitations : org_id
    organizations ||--o{ meetings : org_id
    users ||--o{ meetings : owner_id
    meetings ||--o| minutes : meeting_id
    organizations ||--o{ org_members : org_id
    users ||--o{ org_members : user_id
    meetings ||--o{ participants : meeting_id
    users ||--o{ participants : user_id
    polls ||--o{ poll_votes : poll_id
    users ||--o{ poll_votes : user_id
    meetings ||--o{ polls : meeting_id
    meetings ||--o{ recordings : meeting_id
    segments ||--o| segment_vectors : segment_id
    meetings ||--o{ segment_vectors : meeting_id
    meetings ||--o{ segments : meeting_id
    meetings ||--o{ tasks : meeting_id
    users |o--o{ tasks : owner_id
    segments ||--o{ translations : segment_id
    users |o..o{ invitations : invited_by
    meetings |o..o{ invitations : meeting_id
    users |o..o{ guest_requests : user_id

    chat_messages {
        string id PK
        string meeting_id FK
        string user_id FK
        string name
        text text
        datetime created_at
    }
    documents {
        string id PK
        string meeting_id FK
        string uploader_id FK
        string name
        string mime
        int size
        string original_key
        string pdf_key
        int page_count
        bool allow_download
        int order_idx
        datetime created_at
    }
    guest_links {
        string meeting_id PK, FK
        string code UK
    }
    guest_requests {
        string id PK
        string meeting_id FK
        string name
        string secret_hash
        string status
        string user_id
        datetime created_at
    }
    invitations {
        string id PK
        string email
        string org_id FK
        string meeting_id
        string invited_by
        string role
        datetime created_at
        datetime accepted_at
    }
    login_codes {
        string email PK
        string code_hash
        datetime expires_at
        datetime created_at
        int attempts
    }
    meetings {
        string id PK
        string org_id FK
        string title
        text search_text
        string owner_id FK
        string invite_code UK
        string meet_url
        string platform
        bool invite_only
        bool audio_only
        bool push_to_talk
        bool same_room
        string zoom_password
        text zoom_zak
        datetime zoom_zak_at
        string zoom_host_id
        string status
        datetime scheduled_at
        datetime reminded_at
        datetime started_at
        datetime ended_at
        datetime created_at
    }
    minutes {
        string meeting_id PK, FK
        json data
        text search_text
        string status
        datetime updated_at
    }
    org_members {
        string org_id PK, FK
        string user_id PK, FK
        string role
    }
    organizations {
        string id PK
        string name
        datetime created_at
    }
    participants {
        string meeting_id PK, FK
        string user_id PK, FK
        string role
        string display_lang
    }
    poll_votes {
        string poll_id PK, FK
        string user_id PK, FK
        int option_idx PK
    }
    polls {
        string id PK
        string meeting_id FK
        string question
        json options
        bool is_multiple
        datetime created_at
        datetime closed_at
        int revision
    }
    recordings {
        string id PK
        string meeting_id FK
        string status
        datetime started_at
        int duration_ms
        int size
    }
    segment_vectors {
        string segment_id PK, FK
        string meeting_id FK
        string model
        json vector
    }
    segments {
        string id PK
        string meeting_id FK
        string speaker
        string participant_id
        int start_ms
        int end_ms
        string lang
        text text
        text search_text
        string source
        bigint spoken_at_ms
    }
    tasks {
        string id PK
        string meeting_id FK
        text task
        text owner
        string owner_id FK
        text due_date
        date due_on
        int position
        bool is_done
        datetime done_at
        datetime reminded_at
    }
    translations {
        string segment_id PK, FK
        string target_lang PK
        text text
        string model
    }
    users {
        string id PK
        string email UK
        string name
    }
```
